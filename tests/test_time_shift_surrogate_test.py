"""Tests for the time-shift-surrogate-test skill.

Expected overlaps are by hand from the gap lists, or from the same draws
made here with random.Random(seed).random() and not with the helper. The
scaffold is in tests/test_input_checks.py.
"""

import json
import random
import tempfile
import unicodedata
from fractions import Fraction
from pathlib import Path

from test_input_checks import (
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
    """Return an input. events are (individual, start, end)."""
    data = {
        "method": "keep-song-order",
        "statistic": "count",
        "resamples": 4,
        "seed": 1,
        "alpha": 0.25,
        "start": 0,
        "end": 20,
        "events": [
            {"individual": name, "start": start, "end": end}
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
    """Independent copy of the surrogate loop. animals are (name, songs)."""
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
                "stats": stats,
            }
        )
    return rows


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
            "a overlaps b more than chance: p 0.250000 is below alpha 0.500000",
            "b overlaps a more than chance: p 0.250000 is below alpha 0.500000",
        )

    def test_zero_overlap_has_p_value_one(self):
        # A count cannot be negative, so every surrogate is >= 0 and p is 1.
        events = (("a", 0, 1), ("b", 2, 3))
        judged = self.analyze(timing(events, resamples=2, seed=0))
        self.assert_outcome(judged, "finding", "less than chance", "p 1.000000")
        self.assertEqual(judged["directions"][0]["p_value"], 1.0)
        self.assertEqual(judged["directions"][1]["p_value"], 1.0)
        self.assertEqual(judged["directions"][0]["observed"], 0)
        open_case = self.analyze(timing(events, resamples=2, seed=0, alpha=None))
        self.assert_outcome(open_case, "undetermined", "no alpha was declared")
        self.assertEqual(open_case["directions"][0]["p_value"], 1.0)
        self.assertIsNone(open_case["alpha"])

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
        for value in (0, 5001, 1.5, True, "4"):
            with self.subTest(resamples=value):
                with self.assertRaises(ValueError):
                    analyze(dict(pair, resamples=value))
        for value in (0, 2**32 - 1, 1.0):
            self.assertEqual(analyze(dict(pair, seed=value))["seed"], int(value))
        for value in (-1, 2**32, 0.5, True):
            with self.subTest(seed=value):
                with self.assertRaises(ValueError):
                    analyze(dict(pair, seed=value))
        for value in (1e-6, 0.5, 0.25):
            self.assertEqual(analyze(dict(pair, alpha=value))["alpha"], float(Fraction(str(value))))
        for value in (1e-7, 0.5000001, 1, 0, True, "0.25"):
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
        with self.assertRaisesRegex(ValueError, "end must be after start"):
            analyze(timing((("a", 2, 2), ("b", 4, 5))))
        with self.assertRaisesRegex(ValueError, "start is after"):
            analyze(timing((("a", 0, 1), ("b", 2, 3)), start=1))
        with self.assertRaisesRegex(ValueError, "end is before"):
            analyze(timing((("a", 0, 1), ("b", 2, 3)), end=2))
        with self.assertRaisesRegex(ValueError, "at most end"):
            analyze(timing((("a", 0, 1), ("b", 2, 3)), start=5, end=4))
        # Abutting songs are a gap of 0, which the package allows.
        self.assertEqual(
            analyze(timing((("a", 0, 2), ("a", 2, 4), ("b", 6, 7)), end=10))["outcome"],
            "finding",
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
            what = "event 1: individual"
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
        data["events"][0]["individual"] = deep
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
