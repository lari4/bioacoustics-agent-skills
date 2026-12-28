"""Tests for the time-shift-surrogate-test skill.

Expected overlaps are by hand from the gap lists, or from a replay written
here of the steps that SKILL.md states. The replay follows the helper line by
line, so it catches a later change of the helper and not a mistake that both
share: test_sample_gaps_by_hand and test_keep_gaps_by_hand are for that. The
scaffold is in tests/test_input_checks.py.
"""

import json
import random
import tempfile
import unicodedata
from fractions import Fraction
from pathlib import Path
from unittest import mock

from test_input_checks import (
    EVENT_KEYS,
    REAL_NAMES,
    SKILLS,
    InputCheckTests,
    command,
    example_input,
    example_output,
    fault_text,
    generated_texts,
    is_name,
    module,
)


SUMMARY = (
    "Test whether one animal begins during another's songs more often "
    "than timing surrogates."
)

OUTPUT_KEYS = [
    "outcome",
    "reasons",
    "method",
    "statistic",
    "resamples",
    "seed",
    "start",
    "end",
    "alpha",
    "individuals",
    "directions",
]


def timing(events, **extra):
    """Return an input. events are (singer, start, end), all in one recording."""
    data = {
        "method": "keep-song-order",
        "statistic": "count",
        "resamples": 4,
        "seed": 1,
        "alpha": 0.25,
        "start": 0,
        "end": 20,
        "events": [
            {"recording": "r.wav", "start_s": start, "end_s": end, "label": name}
            for name, start, end in events
        ],
    }
    data.update(extra)
    return data


def permute(rng, items):
    items = list(items)
    for i in range(len(items) - 1, 0, -1):
        j = int(rng.random() * (i + 1))
        items[i], items[j] = items[j], items[i]
    return items


def spaced(rng, total, n_songs):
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


def replay_window(animals, method, statistic, seed, resamples, start, end):
    """Replay the steps of the helper. animals are (name, songs)."""
    prepared = []
    for name, songs in sorted(animals):
        gaps = [songs[0][0] - start]
        for earlier, later in zip(songs, songs[1:]):
            gaps.append(later[0] - earlier[1])
        gaps.append(end - songs[-1][1])
        lengths = [song[1] - song[0] for song in songs]
        prepared.append((name, list(songs), lengths, gaps))
    rng = random.Random(seed)
    surrogates = {}
    for name, _songs, lengths, gaps in prepared:
        surrogates[name] = []
        for _replicate in range(resamples):
            song_lengths, gap_lengths = lengths, gaps
            if method != "keep-song-order" and len(song_lengths) > 1:
                song_lengths = permute(rng, song_lengths)
            if method == "sample-gaps":
                gap_lengths = spaced(rng, sum(gap_lengths, Fraction(0)), len(song_lengths))
            else:
                gap_lengths = permute(rng, gap_lengths)
            surrogates[name].append(place(song_lengths, gap_lengths, start))
    observed = {name: songs for name, songs, _lengths, _gaps in prepared}
    names = [name for name, _songs, _lengths, _gaps in prepared]
    rows = []
    for target, reference in ((names[0], names[1]), (names[1], names[0])):
        obs_count, obs_duration = directed(observed[target], observed[reference])
        observed_value = obs_count if statistic == "count" else obs_duration
        stats = []
        for songs in surrogates[target]:
            count, duration = directed(songs, observed[reference])
            stats.append(count if statistic == "count" else duration)
        hits = sum(stat >= observed_value for stat in stats)
        rows.append(
            {
                "target": target,
                "reference": reference,
                "observed": observed_value,
                "expected": sum((Fraction(stat) for stat in stats), Fraction(0)) / resamples,
                "p": Fraction(hits, resamples),
                "p_less": Fraction(sum(stat <= observed_value for stat in stats), resamples),
                "stats": stats,
            }
        )
    return rows


class Scripted:
    """A random source whose random() gives a stated list of draws."""

    def __init__(self, draws):
        self.draws = list(draws)

    def random(self):
        return self.draws.pop(0)


WORKED = (("a", 0, 2), ("a", 3, 4), ("b", 1, 5))


class TimeShiftSurrogateTests(InputCheckTests):
    NAME = "time-shift-surrogate-test"
    OUTPUT_KEYS = OUTPUT_KEYS

    def analyze(self, data):
        return module(self.NAME)["analyze"](data)

    def test_module_docstring_is_the_summary(self):
        self.assertEqual(module(self.NAME)["__doc__"], SUMMARY)

    def test_worked_example(self):
        output = self.analyze(example_input(self.NAME))
        self.assertEqual(output, example_output(self.NAME))
        self.assert_outcome(output, "pass")
        # By hand. a is [0, 2] and [3, 4], b is [1, 5]. a's second onset is
        # inside b, and b's onset is inside a's first song, so both observed
        # counts are 1. The gap lists from the index pairs in SKILL.md place
        # a at counts 0, 1, 0, 0 against b, and b at counts 0, 0, 1, 0
        # against a. One of four is >= 1, so both p-values are 1/4, equal to
        # alpha, and equal does not fail.
        animals = [
            ("a", [(Fraction(0), Fraction(2)), (Fraction(3), Fraction(4))]),
            ("b", [(Fraction(1), Fraction(5))]),
        ]
        rows = replay_window(
            animals, "keep-song-order", "count", 1, 4, Fraction(0), Fraction(20)
        )
        self.assertEqual([row["stats"] for row in rows], [[0, 1, 0, 0], [0, 0, 1, 0]])
        self.assertEqual(rows[0]["p"], Fraction(1, 4))
        self.assertEqual(rows[1]["p"], Fraction(1, 4))
        self.assertEqual(output["directions"][0]["p_value"], 0.25)
        self.assertEqual(output["directions"][1]["observed"], 1)

    def test_the_first_swap_follows_the_first_draw(self):
        # 0.13436424411240122 * 3 is just above 0.4, so the index is 0.
        # Swapping the ends of [0, 1, 16] gives [16, 1, 0].
        rng = random.Random(1)
        self.assertEqual(rng.random(), 0.13436424411240122)
        self.assertEqual(int(0.13436424411240122 * 3), 0)
        gaps = [Fraction(0), Fraction(1), Fraction(16)]
        gaps[2], gaps[0] = gaps[0], gaps[2]
        self.assertEqual(gaps, [Fraction(16), Fraction(1), Fraction(0)])

    def test_alpha_above_the_p_value_is_more_overlap(self):
        output = self.analyze(timing(WORKED, alpha=0.5))
        self.assert_outcome(
            output,
            "finding",
            '"a" overlaps "b" more than chance: p 0.250000 is below alpha 0.500000',
            '"b" overlaps "a" more than chance: p 0.250000 is below alpha 0.500000',
        )

    def test_too_few_resamples_for_alpha_is_undetermined(self):
        # By hand, the first surrogate of a counts 0 and the observed count is
        # 1, so with one surrogate p is 0, which is below any alpha. By chance
        # alone that happens once in 1 + 1 times.
        few = self.analyze(timing(WORKED, resamples=1, alpha=1e-6))
        self.assertEqual(few["directions"][0]["p_value"], 0.0)
        self.assert_outcome(few, "undetermined")
        self.assertEqual(
            few["reasons"],
            [
                "1 resamples are too few for alpha 0.000001: by chance alone no surrogate "
                "reaches the observed value with a probability of 0.500000, so the p-values "
                "were not judged"
            ],
        )
        # Equal to 1 / (1 + 4) is not above it. The worked example, with both
        # p-values at 1/4, is judged from there on.
        for alpha, outcome in ((0.2, "undetermined"), (0.200001, "pass"), (0.250001, "finding")):
            with self.subTest(alpha=alpha):
                self.assertEqual(self.analyze(timing(WORKED, alpha=alpha))["outcome"], outcome)
        # Too few resamples say nothing about a tie either: one reason only.
        tie = timing((("a", 0, 20), ("b", 5, 6)), method="sample-gaps", resamples=5, alpha=0.05)
        self.assertEqual(len(self.analyze(tie)["reasons"]), 1)

    def test_unrelated_singers_are_seldom_a_finding(self):
        # 120 pairs drawn as sample-gaps draws them: six songs of 1.9 s, put
        # between uniform points on 58 s of silence. Each of the four shares
        # is below 0.05 in at most 2 of 41 pairs by equal ranks, so 24 of 120
        # bounds the pairs with at least one. 5 resamples cannot judge 0.05,
        # and without that rule a share of 0 made many pairs a finding.
        rng = random.Random(3)
        for resamples, most in ((5, 0), (40, 24)):
            found = 0
            for seed in range(120):
                events = []
                for name in "ab":
                    points = sorted(rng.random() * 58 for _ in range(6))
                    for number, point in enumerate(points):
                        at = round(point + 2 * number, 3)
                        events.append((name, at, round(at + 1.9, 3)))
                data = timing(
                    events,
                    end=70,
                    method="sample-gaps",
                    statistic="duration",
                    resamples=resamples,
                    seed=seed,
                    alpha=0.05,
                )
                found += self.analyze(data)["outcome"] == "finding"
            with self.subTest(resamples=resamples):
                self.assertLessEqual(found, most)

    def test_a_finding_on_duration_needs_no_change_in_the_count(self):
        # b [1, 5] has the gaps 1 and 7 in a window of 12, so a surrogate
        # that exchanges them is [7, 11], and with seed 1 all three do. By
        # hand, against a [0, 10], b overlaps for 4 s as observed and for 3 s
        # in each surrogate, and it begins inside a once in all four.
        rows = {}
        for statistic in ("duration", "count"):
            output = self.analyze(
                timing(
                    (("a", 0, 10), ("b", 1, 5)),
                    end=12,
                    statistic=statistic,
                    resamples=3,
                    alpha=0.3,
                )
            )
            rows[statistic] = output["outcome"], *list(output["directions"][1].values())[2:]
        self.assertEqual(rows["duration"], ("finding", 4.0, 3.0, 0.0, 1.0))
        self.assertEqual(rows["count"], ("undetermined", 1, 1.0, 1.0, 1.0))

    def test_duration_counts_only_songs_that_begin_inside(self):
        # The case that SKILL.md states: a [0, 9] and b [1, 10] overlap for
        # 8 s. a began first, so only the direction of b holds them.
        output = self.analyze(
            timing((("a", 0, 9), ("b", 1, 10)), statistic="duration", alpha=None)
        )
        self.assertEqual([row["observed"] for row in output["directions"]], [0.0, 8.0])

    def test_surrogates_that_all_tie_decide_nothing(self):
        # One song of 1 s for each singer, far apart, and only two gaps to
        # exchange. By hand, a is at [0, 1] or [99999, 100000] and b at
        # [50000, 50001] or [49999, 50000], so no surrogate overlaps: every
        # value is 0, the observed one as well, and both shares are 1.
        events = (("a", 0, 1), ("b", 50000, 50001))
        judged = self.analyze(timing(events, end=100000, resamples=20, alpha=0.05))
        self.assert_outcome(
            judged,
            "undetermined",
            'every surrogate of "a" against "b" equals the observed value',
            'every surrogate of "b" against "a" equals the observed value',
        )
        self.assertEqual(len(judged["reasons"]), 2)
        for row in judged["directions"]:
            self.assertEqual(
                (row["observed"], row["expected"], row["p_value"], row["p_value_less"]),
                (0, 0.0, 1.0, 1.0),
            )
        # A tie above 0. The songs of a are [0, 20] whatever the draws, and a
        # song of b always begins inside it: 2 of 2 in every surrogate.
        full = self.analyze(
            timing((("a", 0, 20), ("b", 5, 6), ("b", 9, 10)), method="sample-gaps", resamples=50)
        )
        self.assertEqual(full["outcome"], "undetermined")
        self.assertEqual(full["directions"][1]["observed"], 2)
        self.assertEqual(full["directions"][1]["expected"], 2.0)

    def test_overlap_above_the_mean_is_not_less_than_chance(self):
        # b [5, 6] begins inside a [0.2, 20]. A surrogate of b misses a only
        # when it begins before 0.2, so no surrogate has more than 1 and the
        # share at or below the observed 1 is 1. The share at or above it is
        # high as well, about 1 - 0.2 / 19, and is no sign of avoidance.
        for statistic in ("count", "duration"):
            output = self.analyze(
                timing(
                    (("a", 0.2, 20), ("b", 5, 6)),
                    method="sample-gaps",
                    statistic=statistic,
                    resamples=1000,
                    alpha=0.05,
                )
            )
            row = output["directions"][1]
            with self.subTest(statistic=statistic):
                self.assertGreater(row["observed"], row["expected"])
                self.assertGreater(row["p_value"], 0.95)
                self.assertLess(row["p_value"], 1)
                self.assertEqual(row["p_value_less"], 1.0)
                self.assertFalse([r for r in output["reasons"] if "chance" in r])

    def test_a_singer_in_a_reason_is_written_as_json(self):
        events = (('bird "2"', 0, 20), ("é \\", 5, 6))
        output = self.analyze(timing(events, method="sample-gaps", resamples=20, alpha=0.05))
        self.assertIn(
            'every surrogate of "é \\\\" against "bird \\"2\\"" equals the observed value, '
            "so this direction was not decided",
            output["reasons"],
        )

    def test_less_overlap_than_the_surrogates_is_a_finding(self):
        # a sings [0, 9] and [11, 20], and b [9.5, 10.5] fits in the pause.
        # By hand, a surrogate of b begins evenly on 0 to 19 and misses a on
        # 9 to 11 only (and at the two onsets of a), so about 2 / 19 = 0.105
        # of them are at or below the observed 0.
        data = timing(
            (("a", 0, 9), ("a", 11, 20), ("b", 9.5, 10.5)),
            method="sample-gaps",
            resamples=1000,
        )
        output = self.analyze(data)
        self.assert_outcome(output, "finding", '"b" overlaps "a" less than chance: p 0.')
        row = output["directions"][1]
        self.assertEqual(row["observed"], 0)
        self.assertEqual(row["p_value"], 1.0)
        self.assertAlmostEqual(row["p_value_less"], 2 / 19, delta=0.04)
        # A share equal to alpha is not below it.
        share = row["p_value_less"]
        equal = self.analyze(dict(data, alpha=share))
        self.assertFalse([r for r in equal["reasons"] if '"b" overlaps "a"' in r])
        above = self.analyze(dict(data, alpha=round(share + 0.001, 3)))
        self.assertTrue([r for r in above["reasons"] if '"b" overlaps "a" less' in r])

    def scripted(self, method, resamples, draws):
        """Return the directions for a [0, 2], [5, 8] and b [1, 10] in 0 to 20."""
        source = Scripted(draws)
        with mock.patch("random.Random", lambda seed: source):
            output = self.analyze(
                timing(
                    (("a", 0, 2), ("a", 5, 8), ("b", 1, 10)),
                    method=method,
                    statistic="duration",
                    resamples=resamples,
                )
            )
        self.assertEqual(source.draws, [])  # Each stated draw was used.
        return [
            tuple(row[key] for key in ("observed", "expected", "p_value", "p_value_less"))
            for row in output["directions"]
        ]

    def test_sample_gaps_by_hand(self):
        # The songs of a last 2 and 3, and its silence is 0 + 3 + 12 = 15.
        # Each resample of a draws the order of the two songs, then two
        # points on the silence.
        # 1: 0 exchanges the songs: 3, 2. The points 0.5 and 0.25 are 7.5 and
        #    3.75, in order 3.75 and 7.5, so the gaps are 3.75, 3.75 and 7.5
        #    and the songs [3.75, 6.75] and [10.5, 12.5]. The first is inside
        #    b [1, 10] for 3, the second begins after it. 3.
        # 2: 0.5 is index 1 and leaves 2, 3. The points 0.125 and 0.75 are
        #    1.875 and 11.25, the gaps 1.875, 9.375 and 3.75, the songs
        #    [1.875, 3.875] and [13.25, 16.25]. 2.
        # Observed: [0, 2] begins before b, [5, 8] is inside it. 3. So 1 of 2
        # is at least 3, 2 of 2 are at most 3, and the mean is 5/2.
        # The one song of b lasts 9 and its silence is 11. It is not put in
        # an order, so each resample is one point.
        # 1: 0.125 is 1.375: [1.375, 10.375] begins inside a [0, 2], 0.625.
        # 2: 0.5 is 5.5: [5.5, 14.5] begins inside a [5, 8], 2.5.
        # Observed: b begins at 1 inside [0, 2]. 1. One of 2 is at least 1,
        # one is at most 1, and the mean is 3.125 / 2.
        draws = [0.0, 0.5, 0.25, 0.5, 0.125, 0.75, 0.125, 0.5]
        self.assertEqual(
            self.scripted("sample-gaps", 2, draws),
            [(3.0, 2.5, 0.5, 1.0), (1.0, 1.5625, 0.5, 0.5)],
        )

    def test_keep_gaps_by_hand(self):
        # The gaps of a are 0, 3 and 12. Each resample of a draws the order
        # of the two songs, then two indexes for the gaps: the last of three,
        # then the last of two.
        # 1: 0 gives the songs 3, 2. 0.75 * 3 is index 2 and 0 * 2 index 0,
        #    so the gaps are 3, 0, 12 and the songs [3, 6] and [6, 8], both
        #    inside b [1, 10]. 5.
        # 2: 0 gives 3, 2. 0 and 0 give the gaps 12, 3, 0 and then 3, 12, 0:
        #    [3, 6] and [18, 20]. 3.
        # 3: 0.5 leaves 2, 3. The same gaps give [3, 5] and [17, 20]. 2.
        # Observed 3: two of 3 are at least 3, two at most 3, the mean 10/3.
        # The gaps of b are 1 and 10, one index for each resample.
        # 1 and 3: 0.5 * 2 is index 1, b stays at [1, 10]. 1.
        # 2: 0 exchanges the gaps: [10, 19] begins after a. 0.
        # Observed 1: two of 3 are at least 1, all at most 1, the mean 2/3.
        draws = [0.0, 0.75, 0.0, 0.0, 0.0, 0.0, 0.5, 0.0, 0.0, 0.5, 0.0, 0.5]
        self.assertEqual(
            self.scripted("keep-gaps", 3, draws),
            [
                (3.0, float(Fraction(10, 3)), float(Fraction(2, 3)), float(Fraction(2, 3))),
                (1.0, float(Fraction(2, 3)), float(Fraction(2, 3)), 1.0),
            ],
        )

    def test_no_alpha_is_undetermined(self):
        events = (("a", 0, 1), ("b", 2, 3))
        open_case = self.analyze(timing(events, resamples=2, seed=0, alpha=None))
        self.assert_outcome(open_case, "undetermined", "no alpha was declared")
        self.assertEqual(open_case["directions"][0]["p_value"], 1.0)
        self.assertIsNone(open_case["alpha"])
        self.assertEqual(open_case["reasons"], ["no alpha was declared"])

    def test_events_are_in_the_shared_format(self):
        # docs/skill-contract.md, "Shared event format": the events that the
        # converter writes are read as they are, with all nine keys.
        convert = module("annotation-format-conversion")["analyze"]
        table = (
            "Start (s),End (s),Scientific name,Common name,Confidence,File\n"
            "1,5,b,c,0.9,dawn.wav\n3,4,a,c,0.9,dawn.wav\n0,2,a,c,0.9,dawn.wav\n"
        )
        converted = convert(
            {"format": "birdnet", "table": table, "source_files": 1, "recording": {"duration_s": 20}}
        )
        self.assertEqual(converted["outcome"], "pass", converted["reasons"])
        events = converted["events"]
        self.assertEqual([set(event) for event in events], [set(EVENT_KEYS)] * 3)
        data = dict(example_input(self.NAME), events=events)
        self.assertEqual(self.analyze(data), example_output(self.NAME))
        # The times of two recordings do not share a clock.
        two = json.loads(json.dumps(data))
        two["events"][0]["recording"] = "e.wav"
        with self.assertRaisesRegex(ValueError, "one recording, not 2"):
            self.analyze(two)
        two["events"][0]["recording"] = "d .wav"
        two["events"][1]["recording"] = "d  .wav"
        with self.assertRaisesRegex(ValueError, "differ only in spaces or joiners"):
            self.analyze(two)
        for key in ("recording", "start_s", "end_s", "label"):
            short = json.loads(json.dumps(data))
            del short["events"][1][key]
            with self.subTest(missing=key), self.assertRaisesRegex(KeyError, key):
                self.analyze(short)
        inside = {
            "low_hz": (0, 1e9, 440.5),
            "high_hz": (-1e9, 1e9),
            "score": (-1e12, 1e12, 0.5),
            "channel": (0, 1.0, 10**15),
            "source_row": (0, 10**15),
        }
        outside = {
            "low_hz": (1000000001, float("nan"), "440", True),
            "high_hz": (-1000000001, 10**400),
            "score": (1000000000001, float("inf"), [1]),
            "channel": (-1, 1.5, 10**15 + 1, "1", True),
            "source_row": (-1, 0.5, 10**400),
        }
        for good, cases in ((True, inside), (False, outside)):
            for key, values in cases.items():
                for value in values:
                    changed = json.loads(json.dumps(data))
                    changed["events"][2][key] = value
                    with self.subTest(key=key, value=str(value)[:20]):
                        if good:
                            self.assertEqual(self.analyze(changed), example_output(self.NAME))
                        else:
                            with self.assertRaisesRegex(ValueError, f"event 3: {key} must be"):
                                self.analyze(changed)

    def test_a_shared_onset_does_not_count(self):
        # Both start at 0. The second branch overwrites the flag, so neither
        # direction has a positive duration.
        output = self.analyze(
            timing((("a", 0, 2), ("b", 0, 3)), resamples=1, statistic="duration")
        )
        self.assertEqual(output["directions"][0]["observed"], 0.0)
        self.assertEqual(output["directions"][1]["observed"], 0.0)

    def test_duration_of_the_worked_pair_is_one(self):
        # a [3, 4] against b [1, 5] overlaps by 1. b [1, 5] against a [0, 2]
        # overlaps by 1. The song of a that starts at 0 does not.
        output = self.analyze(timing(WORKED, statistic="duration", resamples=1, seed=0))
        self.assertEqual(output["directions"][0]["observed"], 1.0)
        self.assertEqual(output["directions"][1]["observed"], 1.0)
        animals = [
            ("a", [(Fraction(0), Fraction(2)), (Fraction(3), Fraction(4))]),
            ("b", [(Fraction(1), Fraction(5))]),
        ]
        rows = replay_window(
            animals, "keep-song-order", "duration", 0, 1, Fraction(0), Fraction(20)
        )
        self.assertEqual(output["directions"][0]["p_value"], float(rows[0]["p"]))
        self.assertEqual(output["directions"][1]["expected"], float(rows[1]["expected"]))

    def test_replay_matches_keep_gaps_and_sample_gaps(self):
        events = (("a", 0, 2), ("a", 3, 6), ("b", 1, 4), ("b", 8, 9))
        animals = [
            ("a", [(Fraction(0), Fraction(2)), (Fraction(3), Fraction(6))]),
            ("b", [(Fraction(1), Fraction(4)), (Fraction(8), Fraction(9))]),
        ]
        for method in ("keep-gaps", "sample-gaps", "keep-song-order"):
            output = self.analyze(timing(events, method=method, resamples=5, seed=2))
            rows = replay_window(
                animals, method, "count", 2, 5, Fraction(0), Fraction(20)
            )
            for direction, row in zip(output["directions"], rows):
                self.assertEqual(direction["observed"], int(row["observed"]))
                self.assertEqual(direction["p_value"], float(row["p"]))
                self.assertEqual(direction["p_value_less"], float(row["p_less"]))
                self.assertEqual(direction["expected"], float(row["expected"]))

    def test_the_same_events_in_any_order_agree(self):
        events = [("a", 0, 2), ("a", 3, 4), ("b", 1, 5), ("b", 9, 12)]
        base = self.analyze(timing(events, end=30))
        orders = [events, list(reversed(events))]
        rng = random.Random(4)
        for _draw in range(30):
            order = list(events)
            # A shuffle written here, not in the helper: the helper may not
            # call anything but random().
            for i in range(len(order) - 1, 0, -1):
                j = int(rng.random() * (i + 1))
                order[i], order[j] = order[j], order[i]
            orders.append(order)
        for order in orders:
            self.assertEqual(self.analyze(timing(order, end=30)), base)

    def test_one_song_is_not_permuted_and_the_window_defaults(self):
        data = timing((("a", 1, 2), ("b", 4, 6)), resamples=1, seed=0)
        del data["start"]
        del data["end"]
        output = self.analyze(data)
        self.assertEqual(output["start"], 1.0)
        self.assertEqual(output["end"], 6.0)
        self.assertEqual(output["individuals"][0]["songs"], 1)
        missing = timing((("a", 0, 1), ("b", 2, 3)), resamples=1)
        missing.pop("resamples")
        self.assertEqual(self.analyze(missing)["resamples"], 1000)
        self.assertEqual(self.analyze(timing((("a", 0, 1), ("b", 2, 3)), resamples=None))["resamples"], 1000)

    def test_both_ends_of_every_range(self):
        analyze = self.analyze
        pair = timing((("a", 0, 1), ("b", 2, 3)), resamples=1, seed=0)
        self.assertEqual(analyze(pair)["resamples"], 1)
        self.assertEqual(analyze(dict(pair, resamples=5000))["resamples"], 5000)
        self.assertEqual(analyze(dict(pair, resamples=1.0))["resamples"], 1)
        for value in (0, 5001, 1.5, True, "4", 10**400):
            with self.subTest(resamples=value):
                with self.assertRaises(ValueError):
                    analyze(dict(pair, resamples=value))
        for value in (0, 2**32 - 1, 1.0):
            self.assertEqual(analyze(dict(pair, seed=value))["seed"], int(value))
        for value in (-1, 2**32, 0.5, True, 10**400):
            with self.subTest(seed=value):
                with self.assertRaises(ValueError):
                    analyze(dict(pair, seed=value))
        for value in (1e-6, 0.5, 0.25):
            self.assertEqual(analyze(dict(pair, alpha=value))["alpha"], float(Fraction(str(value))))
        for value in (1e-7, 0.5000001, 1, 0, True, "0.25", 10**400, float("nan")):
            with self.subTest(alpha=value):
                with self.assertRaises(ValueError):
                    analyze(dict(pair, alpha=value))
        wide = timing(
            (("a", -1e10, -1e10 + 1), ("b", 1e10 - 1, 1e10)),
            start=-1e10,
            end=1e10,
            resamples=1,
        )
        self.assertEqual(analyze(wide)["start"], -1e10)
        self.assertEqual(analyze(wide)["end"], 1e10)
        with self.assertRaises(ValueError):
            analyze(timing((("a", 0, 1), ("b", 1e10, 1e10 + 1)), end=1e10 + 1))
        for value in (10**400, -(10**400), float("inf"), float("nan")):
            for data in (
                dict(pair, end=value),
                timing((("a", 0, 1), ("b", 2, value))),
                timing((("a", value, 1), ("b", 2, 3))),
            ):
                with self.assertRaisesRegex(ValueError, "must be a time from -1e10 to 1e10"):
                    analyze(data)
        with self.assertRaises(ValueError):
            analyze(timing((("a", -1e10 - 1, -1e10), ("b", 0, 1)), start=-1e10 - 1))
        # Halves of these whole numbers are exact in a float.
        many_a = [("a", i, i + 0.5) for i in range(200)]
        many_b = [("b", 1000 + i, 1000 + i + 0.5) for i in range(200)]
        self.assertEqual(
            analyze(timing(many_a + many_b, end=1200.5, resamples=1, alpha=None))["individuals"][0]["songs"],
            200,
        )
        with self.assertRaises(ValueError):
            analyze(timing(many_a + many_b + [("a", 900, 900.5)], end=1200.5, resamples=1))
        # 10 * 10 * 1000 is the last legal product. 1001 is the first refused.
        grid = [("a", i, i + 0.5) for i in range(10)] + [("b", 20 + i, 20 + i + 0.5) for i in range(10)]
        self.assertEqual(analyze(timing(grid, end=40, resamples=1000, alpha=None))["resamples"], 1000)
        with self.assertRaisesRegex(ValueError, "at most 100000"):
            analyze(timing(grid, end=40, resamples=1001))

    def test_malformed_input(self):
        self.assert_requires("method", "statistic", "seed", "events")
        analyze = self.analyze
        for value in ([], None, "text", 1, 1.5, True):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    analyze(value)
        pair = timing((("a", 0, 1), ("b", 2, 3)))
        for method in ("sample-gaps", "keep-gaps", "keep-song-order"):
            self.assertEqual(analyze(dict(pair, method=method, resamples=1))["method"], method)
        for value in ("keep", "Keep-Gaps", None, 1):
            with self.subTest(method=value):
                with self.assertRaises(ValueError):
                    analyze(dict(pair, method=value))
        with self.assertRaises(ValueError):
            analyze(dict(pair, statistic="overlap"))
        with self.assertRaisesRegex(ValueError, "exactly 2"):
            analyze(timing((("a", 0, 1), ("b", 2, 3), ("c", 4, 5))))
        with self.assertRaisesRegex(ValueError, "exactly 2"):
            analyze(timing((("a", 0, 1), ("a", 2, 3))))
        with self.assertRaisesRegex(ValueError, "overlapping"):
            analyze(timing((("a", 0, 3), ("a", 2, 4), ("b", 6, 7))))
        with self.assertRaisesRegex(ValueError, "end_s must be after start_s"):
            analyze(timing((("a", 2, 2), ("b", 4, 5))))
        with self.assertRaisesRegex(ValueError, "start is after"):
            analyze(timing((("a", 0, 1), ("b", 2, 3)), start=1))
        with self.assertRaisesRegex(ValueError, "end is before"):
            analyze(timing((("a", 0, 1), ("b", 2, 3)), end=2))
        with self.assertRaisesRegex(ValueError, "at most end"):
            analyze(timing((("a", 0, 1), ("b", 2, 3)), start=5, end=4))
        # Abutting songs are a gap of 0, which the package allows.
        self.assertEqual(
            analyze(timing((("a", 0, 2), ("a", 2, 4), ("b", 6, 7)), end=10))["individuals"],
            [{"individual": "a", "songs": 2}, {"individual": "b", "songs": 1}],
        )
        with self.assertRaisesRegex(ValueError, "2 to 400"):
            analyze(dict(pair, events=[]))
        with self.assertRaisesRegex(ValueError, "differ only in spaces or joiners"):
            analyze(timing((("a b", 0, 1), ("a  b", 2, 3))))
        base = example_input(self.NAME)
        extra = json.loads(json.dumps(base))
        extra["note"] = "ignored"
        extra["events"][0]["note"] = "also ignored"
        self.assertEqual(analyze(base), analyze(extra))
        collided = json.loads(json.dumps(base))
        collided["events"][0]["e\u0301"] = "1"
        collided["events"][0]["\u00e9"] = "2"
        with self.assertRaisesRegex(ValueError, "twice"):
            analyze(collided)
        # The two spellings are one singer, so a and the accented name are
        # two individuals and the accented songs are one list.
        merged = self.analyze(
            timing(
                (("a\u0301", 0, 1), ("\u00e1", 2, 3), ("b", 5, 6)),
                end=10,
                resamples=1,
            )
        )
        # "b" sorts before the accented name, so the song counts are 1 then 2.
        self.assertEqual([row["songs"] for row in merged["individuals"]], [1, 2])

    def test_a_space_or_a_soft_hyphen_is_named_in_the_error(self):
        for label in ("a ", "\u00ad"):
            what = "event 1: label"
            with self.subTest(label=label):
                message = fault_text(what, label)
                with self.assertRaises(ValueError) as caught:
                    self.analyze(timing(((label, 0, 1), ("b", 2, 3))))
                self.assertEqual(str(caught.exception), message)

    def test_real_names_and_generated_names(self):
        self.assertEqual(len(REAL_NAMES), 5)
        names = list(REAL_NAMES.values())
        output = self.analyze(
            timing(
                ((names[0], 0, 1), (names[1], 3, 4)),
                resamples=1,
                alpha=None,
            )
        )
        found_names = {row["individual"] for row in output["individuals"]}
        self.assertEqual(found_names, {names[0], names[1]})
        texts = generated_texts(80, seed=71) + ["a" * 1000, "a" * 1001]
        accepted = refused = 0
        for text in texts:
            name = unicodedata.normalize("NFC", text)
            if not is_name(name) or name == "anchor":
                refused += 1
                with self.assertRaises(ValueError):
                    self.analyze(timing(((text, 0, 1), ("anchor", 2, 3)), resamples=1))
                continue
            accepted += 1
            found = self.analyze(timing(((text, 0, 1), ("anchor", 2, 3)), resamples=1, alpha=None))
            found_names = {row["individual"] for row in found["individuals"]}
            self.assertEqual(found_names, {name, "anchor"})
        self.assertGreater(accepted, 20)
        self.assertGreater(refused, 10)

    def test_command(self):
        result = command(self.NAME, "examples/input.json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), example_output(self.NAME))
        self.assert_command_rejects(dict(example_input(self.NAME), seed=-1), "seed")
        usage = command(self.NAME)
        self.assertNotEqual(usage.returncode, 0)
        self.assertEqual(usage.stdout, "")
        self.assertIn("Usage:", usage.stderr)
        missing = command(self.NAME, "no-such-file.json")
        self.assertNotEqual(missing.returncode, 0)
        self.assertTrue(missing.stderr.startswith("Input error: "), missing.stderr)
        plain = (SKILLS / self.NAME / "examples/input.json").read_bytes()
        mark = b"\xef\xbb\xbf"
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "input.json"
            file.write_bytes(mark + plain)
            bom = command(self.NAME, str(file))
            self.assertEqual(bom.returncode, 0, bom.stderr)
            self.assertEqual(json.loads(bom.stdout), example_output(self.NAME))
            text = plain.decode("utf-8").rstrip()[:-1] + ', "zz": {"a": 1, "a": 1}}'
            file.write_text(text, encoding="utf-8")
            doubled = command(self.NAME, str(file))
            self.assertNotEqual(doubled.returncode, 0)
            self.assertEqual(doubled.stdout, "")
            self.assertIn("one key twice", doubled.stderr)
        deep = []
        for _ in range(100000):
            deep = [deep]
        data = example_input(self.NAME)
        data["events"][0]["label"] = deep
        with self.assertRaises(ValueError):
            self.analyze(data)

    def test_the_output_does_not_grow_with_the_product(self):
        def size(count):
            events = [("a", i, i + 0.5) for i in range(count)]
            events += [("b", 1000 + i, 1000 + i + 0.5) for i in range(count)]
            data = timing(events, end=1000 + count, resamples=1, alpha=None)
            output = self.analyze(data)
            return len(json.dumps(output)) / len(json.dumps(data))

        self.assertLessEqual(size(40), size(20))
