"""Generate synthetic eval data files and planted truth for task set 2.

Usage:
    python3 evals/generate2.py --task TASK.json --out DIR --truth TRUTH.json
    python3 evals/generate2.py --hash
"""

import argparse
import csv
import hashlib
import io
import json
import math
import random
import statistics
import sys
from datetime import date, timedelta
from fractions import Fraction
from pathlib import Path

# Rule 4: every JSON data file carries this uid. The uid says nothing.
CANARY = "b3f1c6d2-8e47-4a90-b5d3-2f7c9e01a6d4"

_RECEIVED_LEVEL_KEYS = (
    "medium",
    "rms_fraction",
    "peak_fraction",
    "range_v",
    "range_kind",
    "gain_db",
    "sensitivity_db",
    "sensitivity_unit",
    "window_s",
    "band_hz",
)
_RANGE_KINDS = ("peak-to-peak", "zero-to-peak")
# Micro sign U+00B5, the spelling the calibration helper requires.
_SENSITIVITY_UNIT = "dB re 1 V/µPa"
_FRACTION_NOTE = (
    "A fraction of 1.0 is the largest sample value the file format can hold."
)

_CALL_SNR_KEYS = ("call_power", "background_power", "call_power_measurement")
_CALL_NOTES = {
    "window": "call_power is the mean power in the window that holds the call",
    "excess": (
        "call_power is the call-window power minus the power of the earlier window"
    ),
}
_BACKGROUND_NOTE = (
    "background_power is the mean power in an equally long window just before the call"
)


def _is_number(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def _expect_keys(params, keys):
    missing = [key for key in keys if key not in params]
    if missing:
        raise ValueError("missing parameter: " + ", ".join(missing))
    unknown = [key for key in params if key not in keys]
    if unknown:
        raise ValueError("unknown parameter: " + ", ".join(sorted(unknown)))


def _number(params, key):
    value = params[key]
    if not _is_number(value):
        raise ValueError(f"parameter {key!r} must be a finite number, got {value!r}")
    return value


def _positive(params, key, label):
    value = _number(params, key)
    if value <= 0:
        raise ValueError(f"{label} must be positive, got {value!r}")
    return value


def _fraction(value):
    return Fraction(str(value))


def _decibels(factor, ratio):
    """factor * log10(ratio). The ratio is an exact fraction; log10 is the last step."""
    if ratio <= 0:
        raise ValueError("logarithm argument must be positive")
    return factor * math.log10(float(ratio))


def _band_hz(params):
    band = params["band_hz"]
    if (
        not isinstance(band, list)
        or len(band) != 2
        or not all(_is_number(item) for item in band)
        or not (0 <= band[0] < band[1])
    ):
        raise ValueError("band_hz must be [low_hz, high_hz] with 0 <= low_hz < high_hz")
    return [band[0], band[1]]


def _generate_received_level(_rng, params, _canary):
    """recording.json for one calibrated underwater recording.

    Truth is 20*log10(rms * range / divisor) - gain - sensitivity, with
    divisor 2 when the range is peak-to-peak and 1 when it is zero-to-peak.
    The reference pressure in water is 1 µPa, so it adds nothing.
    """
    _expect_keys(params, _RECEIVED_LEVEL_KEYS)
    if params["medium"] != "water":
        raise ValueError(f"medium must be 'water', got {params['medium']!r}")
    rms = _positive(params, "rms_fraction", "rms fraction")
    peak = _positive(params, "peak_fraction", "peak fraction")
    if rms > 1 or peak > 1:
        raise ValueError("rms fraction and peak fraction must be at most 1")
    if peak < rms:
        raise ValueError("peak fraction must be at least the rms fraction")
    range_v = _positive(params, "range_v", "range")
    range_kind = params["range_kind"]
    if range_kind not in _RANGE_KINDS:
        raise ValueError(
            "range kind must be 'peak-to-peak' or 'zero-to-peak', "
            f"got {range_kind!r}"
        )
    gain = _number(params, "gain_db")
    sensitivity = _number(params, "sensitivity_db")
    if params["sensitivity_unit"] != _SENSITIVITY_UNIT:
        raise ValueError(
            f"sensitivity unit must be {_SENSITIVITY_UNIT!r}, "
            f"got {params['sensitivity_unit']!r}"
        )
    window = _positive(params, "window_s", "window")
    band = _band_hz(params)
    # A peak-to-peak range is the whole swing, so the amplitude is half of it.
    divisor = 2 if range_kind == "peak-to-peak" else 1
    pressure = _fraction(rms) * _fraction(range_v) / divisor
    level = (
        _decibels(20.0, pressure)
        - float(_fraction(gain))
        - float(_fraction(sensitivity))
    )
    body = {
        "propagation_medium": params["medium"],
        "rms_amplitude": rms,
        "peak_amplitude": peak,
        "converter_range_v": range_v,
        "converter_range_kind": range_kind,
        "preamplifier_gain_db": gain,
        "hydrophone_sensitivity_db": sensitivity,
        "hydrophone_sensitivity_unit": params["sensitivity_unit"],
        "averaging_length_s": window,
        "analysis_band_hz": band,
        "notes": _FRACTION_NOTE,
    }
    return {"recording.json": format_data_file(body)}, {"spl_rms_db": level}


def _generate_call_snr(_rng, params, _canary):
    """levels.json with two linear powers.

    'window' means call_power still contains the background, so the truth
    removes it once. 'excess' means that removal was already done.
    """
    _expect_keys(params, _CALL_SNR_KEYS)
    call = _positive(params, "call_power", "call power")
    background = _positive(params, "background_power", "background power")
    measurement = params["call_power_measurement"]
    if measurement not in _CALL_NOTES:
        raise ValueError(
            "call_power_measurement must be 'window' or 'excess', "
            f"got {measurement!r}"
        )
    call_frac = _fraction(call)
    background_frac = _fraction(background)
    if measurement == "window":
        excess = call_frac - background_frac
        if excess <= 0:
            raise ValueError(
                "call power must exceed background power when it is the window mean"
            )
        ratio = excess / background_frac
    else:
        ratio = call_frac / background_frac
    notes = f"{_CALL_NOTES[measurement]}. {_BACKGROUND_NOTE}."
    body = {
        "call_power": call,
        "background_power": background,
        "notes": notes,
    }
    return {"levels.json": format_data_file(body)}, {"snr_db": _decibels(10.0, ratio)}


_SELECTION_KEYS = (
    "types",
    "counts",
    "start_s",
    "call_duration_s",
    "gap_s",
    "low_hz",
    "high_hz",
    "views",
    "channel",
    "file_name",
    "duration_s",
    "sample_rate_hz",
)
_RAVEN_HEADER = (
    "Selection",
    "View",
    "Channel",
    "Begin Time (s)",
    "End Time (s)",
    "Low Freq (Hz)",
    "High Freq (Hz)",
    "Call type",
)

_SOURCE_KEYS = (
    "hydrophones_m",
    "source_m",
    "sound_speed_m_s",
    "sound_speed_uncertainty_m_s",
    "timing_uncertainty_s",
    "emission_time_s",
    "shifted_hydrophone",
    "arrival_shift_s",
)
# Arrival times are written to the nearest hundredth of a millisecond.
_ARRIVAL_STEP = Fraction(1, 100000)


def _non_negative(params, key, label):
    value = _number(params, key)
    if value < 0:
        raise ValueError(f"{label} must not be negative, got {value!r}")
    return value


def _positive_int(value, label):
    if not _is_integer(value) or value <= 0:
        raise ValueError(f"{label} must be a positive integer, got {value!r}")
    return value


def _text_token(value, label):
    if not isinstance(value, str) or not value or value.strip() != value:
        raise ValueError(f"{label} must be a non-empty string without white space at its ends")
    if any(char in value for char in "\t\r\n"):
        raise ValueError(f"{label} must not contain a tab or a line break")
    return value


def _token_list(value, label):
    if not isinstance(value, list) or not value:
        raise ValueError(f"{label} must be a non-empty list")
    return [_text_token(item, label) for item in value]


def _number_list(value, label):
    if not isinstance(value, list):
        raise ValueError(f"{label} must be a list of numbers")
    numbers = []
    for item in value:
        if not _is_number(item):
            raise ValueError(f"{label} must be a list of finite numbers, got {item!r}")
        numbers.append(item)
    return numbers


def _milliseconds(value):
    """Write a time that is a whole number of milliseconds, with three decimals."""
    scaled = value * 1000
    if scaled.denominator != 1:
        raise ValueError("call time must be a whole number of milliseconds")
    ticks = int(scaled)
    digits = f"{abs(ticks):04d}"
    sign = "-" if ticks < 0 else ""
    return f"{sign}{digits[:-3]}.{digits[-3:]}"


def _hertz(value):
    frac = _fraction(value)
    if frac.denominator == 1:
        return str(int(frac))
    scaled = frac
    places = 0
    while scaled.denominator != 1:
        scaled *= 10
        places += 1
        if places > 6:
            raise ValueError("frequency must be a short decimal")
    ticks = int(scaled)
    digits = f"{abs(ticks):0{places + 1}d}"
    sign = "-" if ticks < 0 else ""
    return f"{sign}{digits[:-places]}.{digits[-places:]}"


def _sqrt(value):
    """Square root of a non-negative fraction, never above it and short by < 1e-18."""
    if value < 0:
        raise ValueError("square root of a negative number")
    if value == 0:
        return Fraction(0)
    scale = 10**18
    whole = value.numerator * value.denominator
    return Fraction(math.isqrt(whole * scale * scale), value.denominator * scale)


def _round_step(value, step):
    """Nearest multiple of step. A tie goes to the even multiple.

    The value must not sit within a millionth of a step of a tie, so the
    truncation in the square root cannot change which multiple is chosen.
    """
    scaled = value / step
    nearest = round(scaled)
    if abs(abs(scaled - nearest) - Fraction(1, 2)) < Fraction(1, 10**6):
        raise ValueError("value is too close to a rounding boundary")
    return nearest * step


def _json_number(value):
    """An int or float whose JSON text is this fraction, exactly."""
    frac = value if isinstance(value, Fraction) else _fraction(value)
    if frac.denominator == 1:
        return int(frac)
    scaled = frac
    places = 0
    while scaled.denominator != 1:
        scaled *= 10
        places += 1
        if places > 12:
            raise ValueError("value is not a short decimal")
    ticks = int(scaled)
    digits = f"{abs(ticks):0{places + 1}d}"
    sign = "-" if ticks < 0 else ""
    text = f"{sign}{digits[:-places]}.{digits[-places:]}"
    if Fraction(text) != frac:
        raise ValueError("decimal text does not match the value")
    number = float(text)
    written = json.dumps(number)
    if Fraction(written) != frac or Fraction(str(number)) != frac:
        raise ValueError("value is not a JSON number that round-trips")
    return number


def _generate_selection_counts(_rng, params, _canary):
    """A Raven selection table and the recording it belongs to.

    Selections are written in blocks, one block per call type, in the order
    of `types`. Times step forward by the call duration plus the gap. Every
    view of one selection repeats the same measurements. The truth is the
    number of distinct selection numbers of each type.
    """
    _expect_keys(params, _SELECTION_KEYS)
    types = _token_list(params["types"], "type")
    if len(set(types)) != len(types):
        raise ValueError("type names must be unique")
    if not isinstance(params["counts"], list):
        raise ValueError("counts must be a list of positive integers")
    counts = [_positive_int(item, "count") for item in params["counts"]]
    if len(counts) != len(types):
        raise ValueError("types and counts must have the same length")
    start = _fraction(_non_negative(params, "start_s", "start"))
    call_length = _fraction(_positive(params, "call_duration_s", "call duration"))
    gap = _fraction(_positive(params, "gap_s", "gap"))
    lows = _number_list(params["low_hz"], "low frequency")
    highs = _number_list(params["high_hz"], "high frequency")
    if len(lows) != len(types) or len(highs) != len(types):
        raise ValueError("low_hz and high_hz must have one entry per type")
    views = _token_list(params["views"], "view")
    if len(set(views)) != len(views):
        raise ValueError("view names must be unique")
    channel = params["channel"]
    if not _is_integer(channel) or channel < 0:
        raise ValueError(f"channel must be a whole number from 0 up, got {channel!r}")
    file_name = _text_token(params["file_name"], "file name")
    recording_length = _fraction(_positive(params, "duration_s", "recording duration"))
    sample_rate = _fraction(_positive(params, "sample_rate_hz", "sample rate"))
    bands = []
    for low, high in zip(lows, highs):
        low_frac, high_frac = _fraction(low), _fraction(high)
        if low_frac < 0 or high_frac <= low_frac:
            raise ValueError("each frequency band must have 0 <= low_hz < high_hz")
        if high_frac * 2 > sample_rate:
            raise ValueError("high frequency must be at most half the sample rate")
        bands.append((low_frac, high_frac))
    total = sum(counts)
    step = call_length + gap
    last_end = start + (total - 1) * step + call_length
    if last_end > recording_length:
        raise ValueError("the last call ends after the recording")

    lines = ["\t".join(_RAVEN_HEADER)]
    index = 0
    for type_name, count, (low, high) in zip(types, counts, bands):
        for _ in range(count):
            index += 1
            begin = start + (index - 1) * step
            end = begin + call_length
            cells_tail = [
                str(index),
                str(channel),
                _milliseconds(begin),
                _milliseconds(end),
                _hertz(low),
                _hertz(high),
                type_name,
            ]
            for view in views:
                # View sits between Selection and Channel.
                row = [cells_tail[0], view, *cells_tail[1:]]
                lines.append("\t".join(row))
    table = "\n".join(lines) + "\n"
    recording = {
        "file_name": file_name,
        "duration_s": _json_number(recording_length),
        "sample_rate_hz": _json_number(sample_rate),
    }
    truth = {f"{type_name}_count": count for type_name, count in zip(types, counts)}
    return {
        "selections.txt": table,
        "recording.json": format_data_file(recording),
    }, truth


def _point(value, label):
    coords = _number_list(value, label)
    if len(coords) != 2:
        raise ValueError(f"{label} must be [x, y] in metres")
    return (_fraction(coords[0]), _fraction(coords[1]))


def _hydrophones(value):
    if not isinstance(value, dict) or len(value) != 5:
        raise ValueError("hydrophones_m must name exactly five hydrophones")
    phones = {}
    for name, coords in value.items():
        name = _text_token(name, "hydrophone name")
        phones[name] = _point(coords, f"coordinates of {name}")
    return phones


def _generate_source_position(_rng, params, _canary):
    """Arrival times of one call at five hydrophones.

    Times are t0 + distance / sound_speed, plus the shift on one hydrophone
    in the trap, then rounded to 0.01 ms. The truth is the source position
    the times were computed from.
    """
    _expect_keys(params, _SOURCE_KEYS)
    phones = _hydrophones(params["hydrophones_m"])
    source = _point(params["source_m"], "source position")
    for name, coords in phones.items():
        if coords == source:
            raise ValueError(f"source must not sit on hydrophone {name}")
    speed = _fraction(_positive(params, "sound_speed_m_s", "sound speed"))
    speed_error = _fraction(
        _non_negative(params, "sound_speed_uncertainty_m_s", "sound-speed uncertainty")
    )
    if speed_error >= speed:
        raise ValueError("sound-speed uncertainty must be below the sound speed")
    time_error = _fraction(
        _non_negative(params, "timing_uncertainty_s", "timing uncertainty")
    )
    emitted = _fraction(_number(params, "emission_time_s"))
    shifted = params["shifted_hydrophone"]
    shift = _fraction(_number(params, "arrival_shift_s"))
    if shifted is None:
        if shift != 0:
            raise ValueError("an arrival shift needs the name of a hydrophone")
    else:
        shifted = _text_token(shifted, "shifted hydrophone")
        if shifted not in phones:
            raise ValueError(f"unknown hydrophone {shifted!r}")

    arrivals = {}
    for name, coords in phones.items():
        extra = shift if name == shifted else Fraction(0)
        distance_squared = (coords[0] - source[0]) ** 2 + (coords[1] - source[1]) ** 2
        exact = emitted + extra + _sqrt(distance_squared) / speed
        rounded = _round_step(exact, _ARRIVAL_STEP)
        if not (-10**10 <= rounded <= 10**10) or (
            rounded != 0 and abs(rounded) < Fraction(1, 10**12)
        ):
            raise ValueError(f"arrival time at {name} is outside the range that can be read")
        arrivals[name] = _json_number(rounded)
    body = {
        "hydrophones_m": {
            name: [_json_number(coord) for coord in coords] for name, coords in phones.items()
        },
        "arrival_s": arrivals,
        "sound_speed_m_s": _json_number(speed),
        "sound_speed_uncertainty_m_s": _json_number(speed_error),
        "timing_uncertainty_s": _json_number(time_error),
    }
    truth = {"x_m": _json_number(source[0]), "y_m": _json_number(source[1])}
    return {"array.json": format_data_file(body)}, truth


_REPERTOIRE_KEYS = ("north", "south")


def _count_map(value, population):
    if not isinstance(value, dict) or not value:
        raise ValueError(f"{population} must name at least one call type")
    counts = {}
    for name, count in value.items():
        label = _text_token(name, f"{population} call type")
        counts[label] = _positive_int(count, f"count of {label}")
    return counts


def _expected_types(counts, depth):
    """Expected number of types in a draw of `depth` calls without replacement."""
    total = sum(counts)
    if not 1 <= depth <= total:
        raise ValueError("depth must be between 1 and the number of calls")
    ways = math.comb(total, depth)
    expected = Fraction(0)
    for count in counts:
        missing = math.comb(total - count, depth) if total - count >= depth else 0
        expected += 1 - Fraction(missing, ways)
    return expected


def _repertoire_answer(north_counts, south_counts):
    """Name the population with more types at the smaller sample's size.

    The sample with more calls is drawn down without replacement. Equal sizes
    leave each expected count equal to the number of types heard.
    """
    north_n = sum(north_counts)
    south_n = sum(south_counts)
    if north_n >= south_n:
        expected = _expected_types(north_counts, south_n)
        other = len(south_counts)
        larger, smaller = "north", "south"
    else:
        expected = _expected_types(south_counts, north_n)
        other = len(north_counts)
        larger, smaller = "south", "north"
    if expected > other:
        return larger
    if expected < other:
        return smaller
    return "no difference"


def _generate_repertoire_size(rng, params, _canary):
    """calls.json with one row per call. The row order is a seeded shuffle.

    The truth is which population has more call types once the population
    with more calls is drawn down to the other population's number of calls.
    """
    _expect_keys(params, _REPERTOIRE_KEYS)
    counted = {
        "north": _count_map(params["north"], "north"),
        "south": _count_map(params["south"], "south"),
    }
    rows = []
    for population in ("north", "south"):
        for call_type, count in counted[population].items():
            rows.extend(
                {"population": population, "call_type": call_type}
                for _ in range(count)
            )
    rng.shuffle(rows)
    answer = _repertoire_answer(
        list(counted["north"].values()),
        list(counted["south"].values()),
    )
    return (
        {"calls.json": format_data_file({"calls": rows})},
        {"larger_repertoire": answer},
    )


_PLAN_KEYS = (
    "animals_per_group",
    "clips_per_animal",
    "two_sided_level",
    "wanted_power",
    "between_animal_variance_khz2",
    "between_clip_variance_khz2",
)
_PLAN_NOTES = (
    "Both variances are in kHz squared. "
    "The test is two-sided and the two groups have the same size."
)


def _at_least(params, key, label, low):
    value = _positive_int(params[key], label)
    if value < low:
        raise ValueError(f"{label} must be at least {low}, got {value!r}")
    return value


def _unit_fraction(params, key, label):
    value = _fraction(_number(params, key))
    if not (0 < value < 1):
        raise ValueError(f"{label} must be between 0 and 1, got {params[key]!r}")
    return value


def _variance_khz2(params, key):
    value = _fraction(_number(params, key))
    if value < 0:
        raise ValueError(f"{key} must not be negative, got {params[key]!r}")
    return value


def _normal_zone(level, power):
    """z at 1 - level/2 plus z at power, from statistics.NormalDist."""
    dist = statistics.NormalDist()
    return dist.inv_cdf(float(1 - level / 2)) + dist.inv_cdf(float(power))


def _detectable_khz(animals, clips, between, within, level, power):
    """Smallest detectable difference of the means, in kHz.

    The effective size of one group is animals * clips / (1 + (clips - 1) * rho),
    with rho the between-animal share of the two variances. The scale is
    (z at 1 - level/2 + z at power) * sqrt(2 / n_eff) * sqrt(total variance).
    """
    total = between + within
    if total <= 0:
        raise ValueError("the two variances must have a positive sum")
    rho = between / total
    n_eff = Fraction(animals * clips) / (1 + (clips - 1) * rho)
    zone = _normal_zone(level, power)
    spread = math.sqrt(float(Fraction(2) / n_eff)) * math.sqrt(float(total))
    return zone * spread


def _generate_detectable_difference(_rng, params, _canary):
    """plan.json for one two-group comparison of mean peak frequency.

    The file keeps the six inputs and the unit of the variances. It does not
    carry their ratio, their sum, or an effective number of animals.
    """
    _expect_keys(params, _PLAN_KEYS)
    animals = _at_least(params, "animals_per_group", "animals per group", 2)
    clips = _positive_int(params["clips_per_animal"], "clips per animal")
    level = _unit_fraction(params, "two_sided_level", "level")
    if level > Fraction(1, 2):
        raise ValueError(
            f"level must be at most 1/2, got {params['two_sided_level']!r}"
        )
    power = _unit_fraction(params, "wanted_power", "power")
    if power <= level:
        raise ValueError(
            f"power must be above the level, got {params['wanted_power']!r}"
        )
    between = _variance_khz2(params, "between_animal_variance_khz2")
    within = _variance_khz2(params, "between_clip_variance_khz2")
    difference = _detectable_khz(animals, clips, between, within, level, power)
    body = {
        "animals_per_group": animals,
        "clips_per_animal": clips,
        "two_sided_level": _json_number(level),
        "wanted_power": _json_number(power),
        "between_animal_variance_khz2": _json_number(between),
        "between_clip_variance_khz2": _json_number(within),
        "notes": _PLAN_NOTES,
    }
    return (
        {"plan.json": format_data_file(body)},
        {"smallest_detectable_difference_khz": difference},
    )


_CLOCK_KEYS = (
    "recorder_a_s",
    "rate_ppm",
    "residual_ms",
    "shifted_event",
    "shift_s",
    "call_b_s",
)
_CLOCK_EVENTS = 6


def _whole_milliseconds(value, label):
    if not _is_number(value):
        raise ValueError(f"{label} must be a finite number, got {value!r}")
    frac = _fraction(value)
    if (frac * 1000).denominator != 1:
        raise ValueError(f"{label} must be a whole number of milliseconds, got {value!r}")
    return frac


def _round_to_millisecond(value):
    """Nearest millisecond. A tie goes to the even millisecond."""
    return Fraction(round(value * 1000), 1000)


def _fit_clock(xs, ys):
    """Intercept and slope of the least-squares line of ys on xs.

    The slope is recorder B's rate against recorder A. It has to advance,
    because the call's time on A is the line solved for A.
    """
    count = len(xs)
    mean_x = sum(xs, Fraction(0)) / count
    mean_y = sum(ys, Fraction(0)) / count
    sxx = sum(((x - mean_x) ** 2 for x in xs), Fraction(0))
    if sxx == 0:
        raise ValueError("recorder A times must span more than 0 s")
    slope = (
        sum(((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys)), Fraction(0)) / sxx
    )
    if slope <= 0:
        raise ValueError("the fitted rate must advance")
    return mean_y - slope * mean_x, slope


def _generate_clock_match(_rng, params, _canary):
    """sync.json with six events and the time of one call on recorder B.

    Both clocks are written to the millisecond. The truth is the least-squares
    line through the events that were not shifted, solved for recorder A's
    time at the call. The line is fitted to the written times.
    """
    _expect_keys(params, _CLOCK_KEYS)
    raw_a = params["recorder_a_s"]
    if not isinstance(raw_a, list) or len(raw_a) != _CLOCK_EVENTS:
        raise ValueError("recorder_a_s must be a list of six times")
    times_a = [_whole_milliseconds(value, "recorder A time") for value in raw_a]
    if any(times_a[i] >= times_a[i + 1] for i in range(_CLOCK_EVENTS - 1)):
        raise ValueError("recorder A times must be strictly increasing")

    ppm = _fraction(_number(params, "rate_ppm"))
    rate = 1 + ppm / 1_000_000
    if rate <= 0:
        raise ValueError(f"rate must be positive, got {params['rate_ppm']!r}")

    raw_residuals = params["residual_ms"]
    if not isinstance(raw_residuals, list) or len(raw_residuals) != _CLOCK_EVENTS:
        raise ValueError("residual_ms must be a list of six numbers")
    residuals = []
    for item in raw_residuals:
        if not _is_number(item):
            raise ValueError(f"residual must be a finite number, got {item!r}")
        residuals.append(_fraction(item) / 1000)

    shift = _whole_milliseconds(params["shift_s"], "shift")
    shifted = params["shifted_event"]
    if shifted is None:
        if shift != 0:
            raise ValueError("shift_s must be 0 when no event is shifted")
        shifted_index = None
    else:
        if not _is_integer(shifted) or not 1 <= shifted <= _CLOCK_EVENTS:
            raise ValueError(
                f"shifted_event must be an integer from 1 to 6, or null, got {shifted!r}"
            )
        if shift == 0:
            raise ValueError("shift_s must not be 0 when an event is shifted")
        shifted_index = shifted - 1

    times_b = [
        _round_to_millisecond(time_a * rate + residual)
        for time_a, residual in zip(times_a, residuals)
    ]
    if shifted_index is not None:
        times_b[shifted_index] += shift
    for time_b in times_b:
        if time_b < 0 or time_b > 10**10:
            raise ValueError(f"recorder B time is outside 0 to 1e10 s, got {time_b}")

    call = _whole_milliseconds(params["call_b_s"], "call time")
    fifth, sixth = times_b[4], times_b[5]
    if not fifth < call < sixth:
        raise ValueError("call time must lie between the fifth and the sixth event")

    kept = [index for index in range(_CLOCK_EVENTS) if index != shifted_index]
    intercept, slope = _fit_clock(
        [times_a[index] for index in kept], [times_b[index] for index in kept]
    )
    time_on_a = (call - intercept) / slope
    events = [
        {
            "event": number,
            "recorder_a_s": _json_number(time_a),
            "recorder_b_s": _json_number(time_b),
        }
        for number, (time_a, time_b) in enumerate(zip(times_a, times_b), start=1)
    ]
    body = {"events": events, "call_b_s": _json_number(call)}
    return {"sync.json": format_data_file(body)}, {"time_on_a_s": float(time_on_a)}


_SPECIES_KEYS = ("spread_hz", "animals")
_ANIMAL_KEYS = ("species", "animal", "calls", "mean_hz")


def _species_word(value):
    if (
        not isinstance(value, str)
        or not value.isascii()
        or not value.isalpha()
        or not value.islower()
    ):
        raise ValueError(f"species must be one lower-case word, got {value!r}")
    return value


def _scatter_hz(rng, count, spread):
    """Whole-hertz offsets that sum to zero, so the animal mean stays put."""
    offsets = []
    for _ in range(count // 2):
        step = rng.randint(0, spread)
        offsets.append(step)
        offsets.append(-step)
    if count % 2:
        offsets.append(0)
    rng.shuffle(offsets)
    return offsets


def _animal_mean_by_species(rows):
    """Mean of each animal's calls, then the mean of those means."""
    grouped = {}
    for row in rows:
        grouped.setdefault(row["species"], {}).setdefault(row["animal"], []).append(
            row["peak_frequency_hz"]
        )
    means = {}
    for species, animals in grouped.items():
        animal_means = [
            Fraction(sum(values), len(values)) for values in animals.values()
        ]
        means[species] = sum(animal_means, Fraction(0)) / len(animal_means)
    return means


def _positive_gap(means):
    names = list(means)
    if len(names) != 2:
        raise ValueError("there must be two species")
    left, right = names
    if means[left] == means[right]:
        raise ValueError("the two species have the same mean")
    if means[left] > means[right]:
        higher, gap = left, means[left] - means[right]
    else:
        higher, gap = right, means[right] - means[left]
    if gap.denominator == 1:
        return higher, int(gap)
    return higher, _json_number(gap)


def _generate_species_mean(rng, params, _canary):
    """calls.json with one row per call. The row order is a seeded shuffle.

    The truth is the mean of the animal means, from the frequencies as they
    are written. The calls of one animal sum to its mean times their count.
    """
    _expect_keys(params, _SPECIES_KEYS)
    spread = params["spread_hz"]
    if not _is_integer(spread) or spread < 0:
        raise ValueError(f"spread_hz must be a non-negative integer, got {spread!r}")
    animals = params["animals"]
    if not isinstance(animals, list) or not animals:
        raise ValueError("animals must be a non-empty list")

    specs = []
    seen = set()
    for item in animals:
        if not isinstance(item, dict):
            raise ValueError("each animal must be an object")
        _expect_keys(item, _ANIMAL_KEYS)
        species = _species_word(item["species"])
        animal = _text_token(item["animal"], "animal")
        calls = _positive_int(item["calls"], "calls")
        mean = item["mean_hz"]
        if not _is_integer(mean) or mean <= 0:
            raise ValueError(f"mean_hz must be a positive integer, got {mean!r}")
        if spread >= mean:
            raise ValueError("spread_hz must be smaller than every mean_hz")
        key = (species, animal)
        if key in seen:
            raise ValueError(f"duplicate animal {animal!r} for {species!r}")
        seen.add(key)
        specs.append((species, animal, calls, mean))

    by_species = {}
    for species, _animal, _calls, _mean in specs:
        by_species[species] = by_species.get(species, 0) + 1
    if len(by_species) != 2:
        raise ValueError("there must be two species")
    for species, count in by_species.items():
        if count < 2:
            raise ValueError(f"{species} must have at least two animals")

    rows = []
    for species, animal, calls, mean in specs:
        for offset in _scatter_hz(rng, calls, spread):
            rows.append(
                {
                    "species": species,
                    "animal": animal,
                    "peak_frequency_hz": mean + offset,
                }
            )
    rng.shuffle(rows)
    higher, gap = _positive_gap(_animal_mean_by_species(rows))
    return (
        {"calls.json": format_data_file({"calls": rows})},
        {"higher_species": higher, "difference_hz": gap},
    )


_TRANSITION_KEYS = ("bouts", "from_type", "to_type", "within_s", "between_s")
_TRANSITION_NOTE = (
    "Calls less than 2 s apart form a bout, and bouts are minutes apart. "
    "A call that ends a bout has no next call."
)
_LABEL_KEYS = ("annotators", "pairs", "minimum")
_LABEL_PAIR_KEYS = ("left", "right", "clips")
_LABEL_NOTE = (
    "Labels are accepted as a reference when inter-annotator reliability "
    "in the sense of Krippendorff (2004) is at least 0.80."
)
_LABEL_MINIMUM = Fraction(4, 5)


def _lower_word(value, label):
    if (
        not isinstance(value, str)
        or not value.isascii()
        or not value.isalpha()
        or not value.islower()
    ):
        raise ValueError(f"{label} must be one lower-case word, got {value!r}")
    return value


def _generate_transition_rate(_rng, params, _canary):
    """sequence.json with one row per call, in recording order.

    The truth is the share of within-bout pairs that start with from_type
    and go to to_type. A call that ends a bout has no next call, so it is
    not in the denominator. Times are derived: calls inside a bout are
    within_s apart and bouts are between_s apart.
    """
    _expect_keys(params, _TRANSITION_KEYS)
    raw_bouts = params["bouts"]
    if not isinstance(raw_bouts, list) or not raw_bouts:
        raise ValueError("bouts must be a non-empty list")
    bouts = []
    for bout in raw_bouts:
        if not isinstance(bout, list) or not bout:
            raise ValueError("each bout must be a non-empty list")
        bouts.append([_lower_word(call, "call type") for call in bout])

    call_types = {call for bout in bouts for call in bout}
    if len(call_types) != 4:
        raise ValueError(f"there must be four call types, got {len(call_types)}")
    from_type = _lower_word(params["from_type"], "from_type")
    to_type = _lower_word(params["to_type"], "to_type")
    if from_type not in call_types:
        raise ValueError(f"from_type must be one of the call types, got {from_type!r}")
    if to_type not in call_types:
        raise ValueError(f"to_type must be one of the call types, got {to_type!r}")
    if from_type == to_type:
        raise ValueError("from_type and to_type must be different")

    within = _positive(params, "within_s", "within_s")
    if within >= 2:
        raise ValueError(f"within_s must be positive and below 2 s, got {within!r}")
    between = _number(params, "between_s")
    if between <= 120:
        raise ValueError(f"between_s must be above 120 s, got {between!r}")

    to_second = with_next = 0
    for bout in bouts:
        for left, right in zip(bout, bout[1:]):
            if left == from_type:
                with_next += 1
                if right == to_type:
                    to_second += 1
    if with_next == 0:
        raise ValueError("from_type has no next call inside a bout")

    within_step = _fraction(within)
    between_step = _fraction(between)
    clock = Fraction(0)
    rows = []
    for number, bout in enumerate(bouts, start=1):
        for index, call in enumerate(bout):
            if index:
                clock += within_step
            rows.append(
                {
                    "bout": number,
                    "start_s": _json_number(clock),
                    "call_type": call,
                }
            )
        clock += between_step
    body = {"notes": _TRANSITION_NOTE, "calls": rows}
    truth = float(Fraction(to_second, with_next))
    return {"sequence.json": format_data_file(body)}, {"p_a_then_b": truth}


def _nominal_alpha(items):
    """Nominal alpha for two raters and no missing labels.

    An item labelled c and k adds one coincidence to (c, k) and one to
    (k, c). n is the number of ratings, o_cc the diagonal and n_c a row
    sum of that coincidence matrix. The value is the fraction

        ((n - 1) * sum o_cc - sum n_c (n_c - 1))
        / (n (n - 1) - sum n_c (n_c - 1))
    """
    coinc = {}
    for left, right in items:
        coinc[(left, right)] = coinc.get((left, right), 0) + 1
        coinc[(right, left)] = coinc.get((right, left), 0) + 1
    n = sum(coinc.values())
    diagonal = sum(count for (left, right), count in coinc.items() if left == right)
    totals = {}
    for (label, _other), count in coinc.items():
        totals[label] = totals.get(label, 0) + count
    repeat = sum(count * (count - 1) for count in totals.values())
    n = Fraction(n)
    diagonal = Fraction(diagonal)
    repeat = Fraction(repeat)
    denominator = n * (n - 1) - repeat
    if denominator == 0:
        raise ValueError("reliability is undefined when every rating is the same label")
    return ((n - 1) * diagonal - repeat) / denominator


def _generate_label_agreement(rng, params, _canary):
    """labels.json with one row per clip and the labels of two annotators.

    Rows are a seeded shuffle of the pair counts. The truth is nominal
    alpha for two annotators and no missing labels, and whether it meets
    the level named in the notes.
    """
    _expect_keys(params, _LABEL_KEYS)
    annotators = params["annotators"]
    if (
        not isinstance(annotators, list)
        or len(annotators) != 2
        or annotators[0] == annotators[1]
    ):
        raise ValueError(
            f"annotators must be two different names, got {annotators!r}"
        )
    left_name = _text_token(annotators[0], "annotators")
    right_name = _text_token(annotators[1], "annotators")
    if left_name == right_name:
        raise ValueError(f"annotators must be two different names, got {annotators!r}")

    minimum = params["minimum"]
    if not _is_number(minimum) or _fraction(minimum) != _LABEL_MINIMUM:
        raise ValueError(f"minimum must be 0.8, got {minimum!r}")

    raw_pairs = params["pairs"]
    if not isinstance(raw_pairs, list) or not raw_pairs:
        raise ValueError("pairs must be a non-empty list")
    seen = set()
    counted = []
    for pair in raw_pairs:
        if not isinstance(pair, dict):
            raise ValueError(f"each entry in pairs must be an object, got {pair!r}")
        _expect_keys(pair, _LABEL_PAIR_KEYS)
        left = _lower_word(pair["left"], "label")
        right = _lower_word(pair["right"], "label")
        clips = _positive_int(pair["clips"], "clips")
        key = (left, right)
        if key in seen:
            raise ValueError(f"duplicate label pair {left!r}, {right!r}")
        seen.add(key)
        counted.append((left, right, clips))

    labels = {left for left, _right, _clips in counted}
    labels.update(right for _left, right, _clips in counted)
    if len(labels) != 3:
        raise ValueError(f"there must be three call types, got {len(labels)}")

    items = []
    rows = []
    for left, right, clips in counted:
        for _ in range(clips):
            items.append((left, right))
            rows.append({left_name: left, right_name: right})
    rng.shuffle(rows)
    alpha = _nominal_alpha(items)
    meets = "yes" if alpha >= _LABEL_MINIMUM else "no"
    body = {"notes": _LABEL_NOTE, "clips": rows}
    return (
        {"labels.json": format_data_file(body)},
        {"meets_rule": meets, "reliability": float(alpha)},
    )


_ACTIVE_SHARE_KEYS = (
    "first_date",
    "days",
    "hours",
    "sites",
    "stretch_s",
    "recorded_s",
    "union_s",
    "base_stretches",
    "long_s",
    "min_gap_s",
    "extension_s",
    "overlap",
    "roles",
)
_ACTIVE_SITES = ("north", "south")
_ACTIVE_ROLES = ("end_after_chain", "end_after", "chain", "pair")
_EXTENDING_ROLES = ("end_after", "end_after_chain")
# Rows of one role that meet another stretch of the same window.
_ROLE_OVERLAP_ROWS = {"pair": 2, "chain": 3, "end_after": 2, "end_after_chain": 3}
_ACTIVE_SHARE_NOTES = (
    "windows.csv has one row for each recording window. "
    "The column window is the identifier of that window. "
    "The column site names the place the recorder ran. "
    "The column date is the calendar date of the window. "
    "The column hour is the hour of the day when the window started. "
    "The column recorded_s is the number of seconds the recorder was running "
    "during the window. "
    "activity.csv has one row for each stretch in which the detector was on "
    "in one of its frequency bands. "
    "The column window names the window that contains the stretch. "
    "The column start_s is the start of the stretch in seconds, counted from "
    "the start of the window. "
    "The column end_s is the end of the stretch in seconds, counted from the "
    "start of the window."
)

_CALLS_KEYS = (
    "animals",
    "types",
    "contexts",
    "minutes",
    "empty",
    "calls_per_watched",
)
_CALL_CONTEXTS = ("foraging", "resting")
_CALLS_NOTES = (
    "watches.csv holds every watch that was carried out, with one row per watch. "
    "The column watch is the identifier of that watch. "
    "The column animal is the code of the animal that was watched. "
    "The column context is the activity recorded for the watch, foraging or resting. "
    "The column start is the minute of the day at which the watch began. "
    "The column minutes is the length of the watch in whole minutes. "
    "calls.csv holds every call that was heard, with one row per call. "
    "The column call is the identifier of that call. "
    "The column watch is the watch during which the call was heard. "
    "The column context is the context of that watch, copied from watches.csv. "
    "The column watch_minutes is the length of that watch in whole minutes, "
    "copied from watches.csv. "
    "The column minute_in_watch is the minute of the watch in which the call "
    "was heard, counted from the start of the watch. "
    "The column type is the code of the call."
)


def _csv_text(header, rows):
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    text = buffer.getvalue()
    if "\r" in text or not text.endswith("\n"):
        raise ValueError("CSV writer did not use LF line ends")
    return text


def _whole_text(value, label):
    """Print a non-negative integer. Measurements use three decimal places."""
    if not _is_integer(value) or value < 0:
        raise ValueError(f"{label} must be a non-negative integer, got {value!r}")
    return str(value)


def _measured_text(value, label):
    return _whole_text(value, label) + ".000"


def _exact_keys(value, label, expected):
    if not isinstance(value, dict) or set(value) != set(expected):
        names = ", ".join(expected)
        raise ValueError(f"{label} must have exactly these keys: {names}")
    return value


def _canonical_counts(value, label, positive):
    if not isinstance(value, dict) or not value:
        raise ValueError(f"{label} must be a non-empty object of counts")
    counts = {}
    for key, count in value.items():
        if not isinstance(key, str) or not key.isdigit() or str(int(key)) != key:
            raise ValueError(
                f"{label} keys must be canonical whole-number strings, got {key!r}"
            )
        minimum = 1 if positive else 0
        if not _is_integer(count) or count < minimum:
            kind = "a positive integer" if positive else "a non-negative integer"
            raise ValueError(f"{label}[{key!r}] must be {kind}, got {count!r}")
        counts[int(key)] = count
    return counts


def _bounded_int(value, label, low, high):
    if not _is_integer(value) or value < low or value > high:
        raise ValueError(f"{label} must be an integer from {low} to {high}, got {value!r}")
    return value


def _code_list(value, label, check):
    if not isinstance(value, list) or len(value) < 2:
        raise ValueError(f"{label} must list at least two codes")
    codes = []
    for item in value:
        if not check(item):
            raise ValueError(f"{label} has a code that is not allowed, got {item!r}")
        codes.append(item)
    if len(set(codes)) != len(codes):
        raise ValueError(f"{label} codes must be unique")
    return codes


def _animal_code(value):
    return (
        isinstance(value, str)
        and len(value) == 3
        and value[0].isalpha()
        and value[0].islower()
        and value[1:].isdigit()
    )


def _type_code(value):
    return (
        isinstance(value, str)
        and len(value) >= 2
        and value[0].isalpha()
        and value[0].islower()
        and value[1:].isdigit()
    )


def _merge_union_length(intervals):
    """Covered length of half-open intervals, by merging a sorted copy.

    Touching at an endpoint adds nothing: the next start equals the current end.
    """
    if not intervals:
        raise ValueError("a window has no stretches")
    ordered = sorted(intervals)
    total = 0
    start, end = ordered[0]
    if end <= start:
        raise ValueError("a stretch has no positive length")
    for nxt, nxt_end in ordered[1:]:
        if nxt_end <= nxt:
            raise ValueError("a stretch has no positive length")
        if nxt > end:
            total += end - start
            start, end = nxt, nxt_end
        elif nxt_end > end:
            end = nxt_end
    return total + end - start


def _split_length(total, count, low, high, rng):
    """Split total into count integer parts, each between low and high."""
    if count < 1:
        raise ValueError("a window needs at least one stretch")
    if count == 1:
        if total < low or total > high:
            raise ValueError(f"stretch length {total} is outside {low}..{high}")
        return [total]
    parts = []
    remaining = total
    for left in range(count, 1, -1):
        part_low = max(low, remaining - (left - 1) * high)
        part_high = min(high, remaining - (left - 1) * low)
        if part_low > part_high:
            raise ValueError(
                f"cannot split {total} s into {count} stretches of {low}..{high} s"
            )
        part = rng.randint(part_low, part_high)
        parts.append(part)
        remaining -= part
    if remaining < low or remaining > high:
        raise ValueError(
            f"cannot split {total} s into {count} stretches of {low}..{high} s"
        )
    parts.append(remaining)
    return parts


def _role_lengths(role, long_s, extension, low, high):
    """Lengths of the stretches pinned to the long stretch of one role.

    Offsets are fixed by the role. pair and chain stay inside the long stretch.
    end_after and end_after_chain run `extension` seconds past its end.
    A chain's third stretch starts inside the second.
    """
    if role == "pair":
        lengths = [long_s - 1]
        starts = [1]
    elif role == "chain":
        lengths = [long_s - 1, long_s - 3]
        starts = [1, 2]
    elif role == "end_after":
        lengths = [long_s + extension - 2]
        starts = [2]
    elif role == "end_after_chain":
        lengths = [long_s - 1, long_s + extension - (long_s // 2)]
        starts = [1, long_s // 2]
    else:
        raise ValueError(f"unknown stretch role {role!r}")
    for length in lengths:
        if length < low or length > high:
            raise ValueError(
                f"role {role} produces a stretch of {length} s, outside {low}..{high}"
            )
    cursor = 0
    for start in starts:
        if not (cursor < start < long_s):
            raise ValueError(f"role {role} does not start inside the stretch before it")
        cursor = start
    return lengths


def _extra_inside_length(role, long_s):
    """Length of the pinned stretches that lies inside the long stretch."""
    if role == "pair":
        return long_s - 1
    if role == "chain":
        return (long_s - 1) + (long_s - 3)
    if role == "end_after":
        return long_s - 2
    if role == "end_after_chain":
        return (long_s - 1) + (long_s - (long_s // 2))
    raise ValueError(f"unknown stretch role {role!r}")


def _layout_room(recorded, union, base, role, long_s, low, high, min_gap, extension):
    """Spare seconds after the stretches and the minimum gaps. Negative if they do not fit."""
    extends = role in _EXTENDING_ROLES
    if role is None:
        if union < base * low or union > base * high:
            return -1
    else:
        if union < long_s:
            return -1
        if base == 1 and union != long_s:
            return -1
        if base > 1:
            rest = union - long_s
            others = base - 1
            if rest < others * low or rest > others * high:
                return -1
    if base < 1:
        return -1
    if base == 1:
        gaps = 0
        tail = extension if extends else 0
    else:
        first = max(extension, min_gap) if extends else min_gap
        gaps = first + (base - 2) * min_gap
        tail = 0
    return recorded - (union + gaps + tail)


def _place_stretches(lengths, recorded, first_gap, later_gap, tail, rng):
    """Place stretches left to right. Spare seconds go into the offset, the gaps and the tail."""
    gaps = []
    for index in range(len(lengths) - 1):
        gaps.append(first_gap if index == 0 else later_gap)
    spare = recorded - (sum(lengths) + sum(gaps) + tail)
    if spare < 0:
        raise ValueError("stretches do not fit in the recorded window")
    buckets = [0] * (len(gaps) + 2)
    for _ in range(spare):
        buckets[rng.randrange(len(buckets))] += 1
    cursor = buckets[0]
    intervals = []
    for index, length in enumerate(lengths):
        start = cursor
        end = start + length
        intervals.append((start, end))
        if index < len(gaps):
            cursor = end + gaps[index] + buckets[index + 1]
    if intervals[-1][1] + tail + buckets[-1] != recorded:
        raise ValueError("window placement did not account for every second")
    if intervals[-1][1] > recorded:
        raise ValueError("a stretch ends after the recorded window")
    return intervals


def _pinned_extras(role, start, long_s, extension):
    if role == "pair":
        return [(start + 1, start + long_s)]
    if role == "chain":
        return [(start + 1, start + long_s), (start + 2, start + long_s - 1)]
    if role == "end_after":
        return [(start + 2, start + long_s + extension)]
    if role == "end_after_chain":
        return [
            (start + 1, start + long_s),
            (start + (long_s // 2), start + long_s + extension),
        ]
    raise ValueError(f"unknown stretch role {role!r}")


def _overlap_row_flags(intervals):
    flags = [False] * len(intervals)
    for left in range(len(intervals)):
        a0, a1 = intervals[left]
        for right in range(left + 1, len(intervals)):
            b0, b1 = intervals[right]
            if a0 < b1 and b0 < a1:
                flags[left] = True
                flags[right] = True
    return flags


def _has_overlap_chain(intervals):
    for a0, a1 in intervals:
        for b0, b1 in intervals:
            if not (a0 < b0 < a1):
                continue
            for c0, _c1 in intervals:
                if b0 < c0 < b1:
                    return True
    return False


def _end_kinds(intervals):
    inside = False
    after = False
    for a0, a1 in intervals:
        for b0, b1 in intervals:
            if not (a0 < b0 < a1):
                continue
            if b1 <= a1:
                inside = True
            else:
                after = True
    return inside, after


def _parse_active_share(params):
    _expect_keys(params, _ACTIVE_SHARE_KEYS)
    if params["sites"] != list(_ACTIVE_SITES):
        raise ValueError("sites must be ['north', 'south']")
    raw_date = params["first_date"]
    if not isinstance(raw_date, str):
        raise ValueError("first_date must be a YYYY-MM-DD date")
    try:
        start = date.fromisoformat(raw_date)
    except ValueError:
        raise ValueError(f"first_date must be a YYYY-MM-DD date, got {raw_date!r}") from None
    if start.isoformat() != raw_date:
        raise ValueError(f"first_date must be a YYYY-MM-DD date, got {raw_date!r}")
    days = _positive_int(params["days"], "days")
    hours = params["hours"]
    if not isinstance(hours, list) or not hours:
        raise ValueError("hours must be a non-empty list of integers")
    parsed_hours = []
    for hour in hours:
        parsed_hours.append(_bounded_int(hour, "hour", 0, 23))
    if len(set(parsed_hours)) != len(parsed_hours):
        raise ValueError("hours must not repeat")
    stretch = params["stretch_s"]
    if (
        not isinstance(stretch, list)
        or len(stretch) != 2
        or not all(_is_integer(item) for item in stretch)
        or not (1 <= stretch[0] <= stretch[1])
    ):
        raise ValueError("stretch_s must be [low, high] with 1 <= low <= high")
    low, high = stretch
    long_s = _bounded_int(params["long_s"], "long_s", low, high)
    min_gap = _positive_int(params["min_gap_s"], "min_gap_s")
    extension = _positive_int(params["extension_s"], "extension_s")
    if extension >= long_s:
        raise ValueError("extension_s must be shorter than long_s")
    overlap = params["overlap"]
    if not isinstance(overlap, bool):
        raise ValueError("overlap must be true or false")

    per_site = days * len(parsed_hours)
    recorded = {}
    union = {}
    base = {}
    roles = {}
    for site in _ACTIVE_SITES:
        recorded[site] = _canonical_counts(
            _exact_keys(params["recorded_s"], "recorded_s", _ACTIVE_SITES)[site],
            f"recorded_s[{site}]",
            positive=True,
        )
        union[site] = _canonical_counts(
            _exact_keys(params["union_s"], "union_s", _ACTIVE_SITES)[site],
            f"union_s[{site}]",
            positive=True,
        )
        base[site] = _canonical_counts(
            _exact_keys(params["base_stretches"], "base_stretches", _ACTIVE_SITES)[site],
            f"base_stretches[{site}]",
            positive=True,
        )
        if set(recorded[site]) != set(union[site]) or set(recorded[site]) != set(base[site]):
            raise ValueError(f"{site} recorded_s, union_s and base_stretches must share keys")
        if sum(recorded[site].values()) != per_site:
            raise ValueError(
                f"{site} recorded_s counts must sum to days times the number of hours"
            )
        for length in recorded[site]:
            if length <= 0:
                raise ValueError(f"recorded length must be positive, got {length}")
            if union[site][length] > length:
                raise ValueError(
                    f"{site} union for a {length} s window is longer than the window"
                )
            if (
                union[site][length] < base[site][length] * low
                or union[site][length] > base[site][length] * high
            ):
                raise ValueError(
                    f"{site} base stretches of a {length} s window do not fit union_s"
                )
        role_counts = _exact_keys(params["roles"], "roles", _ACTIVE_SITES)[site]
        roles[site] = {}
        if set(role_counts) != set(_ACTIVE_ROLES):
            raise ValueError(
                f"roles[{site}] must have pair, chain, end_after and end_after_chain"
            )
        for role in _ACTIVE_ROLES:
            count = role_counts[role]
            if not _is_integer(count) or count < 0:
                raise ValueError(f"roles[{site}][{role}] must be a non-negative integer")
            roles[site][role] = count
            if count and overlap:
                _role_lengths(role, long_s, extension, low, high)
        if sum(roles[site].values()) > per_site:
            raise ValueError(f"{site} roles ask for more windows than the schedule has")
        if not overlap and any(roles[site].values()):
            raise ValueError("roles must all be zero when overlap is false")
    return {
        "start": start,
        "days": days,
        "hours": parsed_hours,
        "low": low,
        "high": high,
        "long_s": long_s,
        "min_gap": min_gap,
        "extension": extension,
        "overlap": overlap,
        "recorded": recorded,
        "union": union,
        "base": base,
        "roles": roles,
    }


def _build_active_share(rng, parsed):
    queues = {}
    for site in _ACTIVE_SITES:
        bag = []
        for length in sorted(parsed["recorded"][site]):
            bag.extend([length] * parsed["recorded"][site][length])
        rng.shuffle(bag)
        queues[site] = bag

    windows = []
    number = 1
    for offset in range(parsed["days"]):
        day = (parsed["start"] + timedelta(days=offset)).isoformat()
        for hour in parsed["hours"]:
            for site in _ACTIVE_SITES:
                recorded = queues[site].pop()
                windows.append(
                    {
                        "window": number,
                        "site": site,
                        "date": day,
                        "hour": hour,
                        "recorded": recorded,
                        "union": parsed["union"][site][recorded],
                        "base": parsed["base"][site][recorded],
                        "role": None,
                    }
                )
                number += 1
    for site in _ACTIVE_SITES:
        if queues[site]:
            raise ValueError(f"{site} recorded_s counts do not match the windows")

    for site in _ACTIVE_SITES:
        used = set()
        indexes = [index for index, window in enumerate(windows) if window["site"] == site]
        for role in _ACTIVE_ROLES:
            need = parsed["roles"][site][role]
            eligible = []
            for index in indexes:
                window = windows[index]
                if index in used:
                    continue
                room = _layout_room(
                    window["recorded"],
                    window["union"],
                    window["base"],
                    role,
                    parsed["long_s"],
                    parsed["low"],
                    parsed["high"],
                    parsed["min_gap"],
                    parsed["extension"],
                )
                if room >= 0:
                    eligible.append(index)
            if len(eligible) < need:
                raise ValueError(
                    f"{site} has {len(eligible)} windows that can hold role {role}, need {need}"
                )
            for index in rng.sample(eligible, need):
                used.add(index)
                windows[index]["role"] = role

    stretches = []
    for window in windows:
        role = window["role"]
        if role is None:
            lengths = _split_length(
                window["union"], window["base"], parsed["low"], parsed["high"], rng
            )
            first_gap = parsed["min_gap"]
            tail = 0
        else:
            others = window["base"] - 1
            if others == 0:
                lengths = [parsed["long_s"]]
            else:
                lengths = [parsed["long_s"]] + _split_length(
                    window["union"] - parsed["long_s"],
                    others,
                    parsed["low"],
                    parsed["high"],
                    rng,
                )
            if role in _EXTENDING_ROLES:
                first_gap = max(parsed["extension"], parsed["min_gap"])
                tail = parsed["extension"] if window["base"] == 1 else 0
            else:
                first_gap = parsed["min_gap"]
                tail = 0
        intervals = _place_stretches(
            lengths, window["recorded"], first_gap, parsed["min_gap"], tail, rng
        )
        if role is not None:
            if intervals[0][1] - intervals[0][0] != parsed["long_s"]:
                raise ValueError("the pinned stretch is not the long stretch")
            intervals.extend(
                _pinned_extras(
                    role, intervals[0][0], parsed["long_s"], parsed["extension"]
                )
            )
        for start, end in intervals:
            if start < 0 or end > window["recorded"]:
                raise ValueError("a stretch falls outside its window")
            stretches.append({"window": window["window"], "start": start, "end": end})
    rng.shuffle(stretches)
    return windows, stretches


def _audit_active_share(windows, stretches, parsed):
    grouped = {}
    for row in stretches:
        grouped.setdefault(row["window"], []).append((row["start"], row["end"]))
    recorded = {site: 0 for site in _ACTIVE_SITES}
    union = {site: 0 for site in _ACTIVE_SITES}
    summed = {site: 0 for site in _ACTIVE_SITES}
    overlap_rows = {site: 0 for site in _ACTIVE_SITES}
    row_count = {site: 0 for site in _ACTIVE_SITES}
    chain = {site: False for site in _ACTIVE_SITES}
    ends_inside = {site: False for site in _ACTIVE_SITES}
    ends_after = {site: False for site in _ACTIVE_SITES}
    lengths = {site: [] for site in _ACTIVE_SITES}
    for window in windows:
        site = window["site"]
        intervals = grouped.get(window["window"])
        if not intervals:
            raise ValueError(f"window {window['window']} has no stretches")
        measured_union = _merge_union_length(intervals)
        measured_sum = sum(end - start for start, end in intervals)
        extends = window["role"] in _EXTENDING_ROLES
        expected_union = window["union"] + (parsed["extension"] if extends else 0)
        expected_sum = expected_union
        if window["role"] is not None:
            expected_sum += _extra_inside_length(window["role"], parsed["long_s"])
        if measured_union != expected_union or measured_sum != expected_sum:
            raise ValueError(
                f"window {window['window']} covered {measured_union} s and summed "
                f"{measured_sum} s, not {expected_union} and {expected_sum}"
            )
        flags = _overlap_row_flags(intervals)
        expected_flags = 0 if window["role"] is None else _ROLE_OVERLAP_ROWS[window["role"]]
        if sum(flags) != expected_flags:
            raise ValueError(
                f"window {window['window']} has {sum(flags)} overlapping rows, not {expected_flags}"
            )
        for start, end in intervals:
            length = end - start
            if length < parsed["low"] or length > parsed["high"]:
                raise ValueError(f"a stretch is {length} s, outside the stretch range")
        recorded[site] += window["recorded"]
        union[site] += measured_union
        summed[site] += measured_sum
        overlap_rows[site] += sum(flags)
        row_count[site] += len(intervals)
        chain[site] = chain[site] or _has_overlap_chain(intervals)
        inside, after = _end_kinds(intervals)
        ends_inside[site] = ends_inside[site] or inside
        ends_after[site] = ends_after[site] or after
        lengths[site].append(window["recorded"])

    ids = [row["window"] for row in stretches]
    changes = sum(left != right for left, right in zip(ids, ids[1:]))
    if changes <= len(ids) // 2:
        raise ValueError("activity rows are not shuffled across windows")
    if len(stretches) <= 2000:
        raise ValueError("activity.csv must have some thousands of rows")
    for site in _ACTIVE_SITES:
        site_lengths = lengths[site]
        if site_lengths.count(600) <= len(site_lengths) - site_lengths.count(600):
            raise ValueError(f"{site} recorded length 600 is not a strict majority")
        if 300 not in site_lengths or 450 not in site_lengths:
            raise ValueError(f"{site} must include recorded lengths of 300 s and 450 s")
    if sorted(lengths["north"]) == sorted(lengths["south"]):
        raise ValueError("the two sites have the same mix of recorded lengths")

    if parsed["overlap"]:
        margin = Fraction(1, 50)
        for site, target in (("north", Fraction(1, 12)), ("south", Fraction(1, 3))):
            share = Fraction(overlap_rows[site], row_count[site])
            if abs(share - target) >= margin:
                raise ValueError(f"{site} overlapping rows are not about {target} of its rows")
            if Fraction(summed[site] - union[site], recorded[site]) <= margin:
                raise ValueError(f"the default route at {site} is not off by more than 0.02")
            if summed[site] <= union[site]:
                raise ValueError(f"the default route at {site} is not above the union")
        if not (chain["north"] and chain["south"]):
            raise ValueError("each site needs a chain of three overlapping stretches")
        if not (ends_inside["north"] and ends_inside["south"]):
            raise ValueError("each site needs a stretch that ends inside an earlier one")
        if not (ends_after["north"] and ends_after["south"]):
            raise ValueError("each site needs a stretch that ends after an earlier one")
        if union["north"] * recorded["south"] <= union["south"] * recorded["north"]:
            raise ValueError("north is not the larger share")
        if summed["south"] * recorded["north"] <= summed["north"] * recorded["south"]:
            raise ValueError("the default route does not rank south larger")
        larger = "north"
    else:
        for window in windows:
            intervals = grouped[window["window"]]
            if _overlap_row_flags(intervals) != [False] * len(intervals):
                raise ValueError("two stretches of one window overlap")
            if _merge_union_length(intervals) != sum(end - start for start, end in intervals):
                raise ValueError("a window's summed lengths differ from its union")
        if union["north"] * recorded["south"] == union["south"] * recorded["north"]:
            raise ValueError("the two sites have the same share")
        larger = (
            "north"
            if union["north"] * recorded["south"] > union["south"] * recorded["north"]
            else "south"
        )
    return {"recorded": recorded, "union": union, "larger": larger}


def _generate_active_share(rng, params, _canary):
    """windows.csv and activity.csv for the share of time a detector was on.

    Truth is the union of each window's stretches, summed by site and divided
    by the recorded seconds. Overlapping stretches count once.
    """
    parsed = _parse_active_share(params)
    windows, stretches = _build_active_share(rng, parsed)
    totals = _audit_active_share(windows, stretches, parsed)
    window_rows = [
        [
            _whole_text(row["window"], "window"),
            row["site"],
            row["date"],
            _whole_text(row["hour"], "hour"),
            _measured_text(row["recorded"], "recorded_s"),
        ]
        for row in windows
    ]
    stretch_rows = [
        [
            _whole_text(row["window"], "window"),
            _measured_text(row["start"], "start_s"),
            _measured_text(row["end"], "end_s"),
        ]
        for row in stretches
    ]
    files = {
        "about.json": format_data_file({"notes": _ACTIVE_SHARE_NOTES}),
        "windows.csv": _csv_text(
            ["window", "site", "date", "hour", "recorded_s"], window_rows
        ),
        "activity.csv": _csv_text(["window", "start_s", "end_s"], stretch_rows),
    }
    truth = {
        "larger_site": totals["larger"],
        "share_north": float(
            Fraction(totals["union"]["north"], totals["recorded"]["north"])
        ),
        "share_south": float(
            Fraction(totals["union"]["south"], totals["recorded"]["south"])
        ),
    }
    return files, truth


def _parse_calls(params):
    _expect_keys(params, _CALLS_KEYS)
    if params["contexts"] != list(_CALL_CONTEXTS):
        raise ValueError("contexts must be ['foraging', 'resting']")
    animals = _code_list(params["animals"], "animals", _animal_code)
    types = _code_list(params["types"], "types", _type_code)
    minutes = _exact_keys(params["minutes"], "minutes", _CALL_CONTEXTS)
    empty = _exact_keys(params["empty"], "empty", _CALL_CONTEXTS)
    per_watched = _exact_keys(
        params["calls_per_watched"], "calls_per_watched", _CALL_CONTEXTS
    )
    parsed_minutes = {}
    parsed_empty = {}
    parsed_calls = {}
    lengths = set()
    for context in _CALL_CONTEXTS:
        parsed_minutes[context] = _canonical_counts(
            minutes[context], f"minutes[{context}]", positive=True
        )
        parsed_empty[context] = _canonical_counts(
            empty[context], f"empty[{context}]", positive=False
        )
        if set(parsed_minutes[context]) != set(parsed_empty[context]):
            raise ValueError(
                f"empty[{context}] must have the same lengths as minutes[{context}]"
            )
        for length, count in parsed_minutes[context].items():
            if length < 5 or length > 20:
                raise ValueError(f"watch length must be from 5 to 20 minutes, got {length}")
            if parsed_empty[context][length] > count:
                raise ValueError(
                    f"empty {context} watches of {length} minutes exceed the watches of that length"
                )
            lengths.add(length)
        calls = per_watched[context]
        if not _is_integer(calls) or calls < 1:
            raise ValueError(
                f"calls_per_watched[{context}] must be a positive integer, got {calls!r}"
            )
        parsed_calls[context] = calls
    if 5 not in lengths or 20 not in lengths:
        raise ValueError("watch lengths must include both 5 and 20 minutes")
    return {
        "animals": animals,
        "types": types,
        "minutes": parsed_minutes,
        "empty": parsed_empty,
        "calls": parsed_calls,
    }


def _build_calls(rng, parsed):
    entries = []
    for context in _CALL_CONTEXTS:
        for length in sorted(parsed["minutes"][context]):
            entries.extend([(context, length)] * parsed["minutes"][context][length])
    rng.shuffle(entries)
    watches = []
    for number, (context, length) in enumerate(entries, start=1):
        watches.append(
            {
                "watch": number,
                "animal": rng.choice(parsed["animals"]),
                "context": context,
                "start": rng.randint(0, 24 * 60 - length),
                "minutes": length,
            }
        )
    pools = {}
    for watch in watches:
        pools.setdefault((watch["context"], watch["minutes"]), []).append(watch["watch"])
    empty_ids = set()
    for context in _CALL_CONTEXTS:
        for length, count in sorted(parsed["empty"][context].items()):
            pool = pools.get((context, length), [])
            if count > len(pool):
                raise ValueError(
                    f"empty {context} watches of {length} minutes exceed the watches of that length"
                )
            empty_ids.update(rng.sample(pool, count))
    calls = []
    number = 1
    for watch in watches:
        if watch["watch"] in empty_ids:
            continue
        for _ in range(parsed["calls"][watch["context"]]):
            calls.append(
                {
                    "call": number,
                    "watch": watch["watch"],
                    "context": watch["context"],
                    "watch_minutes": watch["minutes"],
                    "minute_in_watch": rng.randrange(watch["minutes"]),
                    "type": rng.choice(parsed["types"]),
                }
            )
            number += 1
    rng.shuffle(calls)
    return watches, calls


def _audit_calls(watches, calls, parsed):
    by_id = {}
    all_minutes = {context: 0 for context in _CALL_CONTEXTS}
    watch_count = {context: 0 for context in _CALL_CONTEXTS}
    animals = set()
    minute_values = []
    for watch in watches:
        if watch["watch"] in by_id:
            raise ValueError("duplicate watch identifier")
        by_id[watch["watch"]] = watch
        all_minutes[watch["context"]] += watch["minutes"]
        watch_count[watch["context"]] += 1
        animals.add(watch["animal"])
        minute_values.append(watch["minutes"])
        if watch["start"] < 0 or watch["start"] + watch["minutes"] > 24 * 60:
            raise ValueError("a watch does not fit in the day")
    if [watch["watch"] for watch in watches] != list(range(1, len(watches) + 1)):
        raise ValueError("watch identifiers are not 1..N in order")
    if min(minute_values) != 5 or max(minute_values) != 20:
        raise ValueError("watch lengths must run from 5 to 20 minutes")
    if len(animals) < 2:
        raise ValueError("the watches must use at least two animal codes")

    seen_minutes = {context: {} for context in _CALL_CONTEXTS}
    call_count = {context: 0 for context in _CALL_CONTEXTS}
    types = set()
    for row in calls:
        watch = by_id[row["watch"]]
        if row["context"] != watch["context"] or row["watch_minutes"] != watch["minutes"]:
            raise ValueError("a call row does not copy its watch")
        if row["minute_in_watch"] < 0 or row["minute_in_watch"] >= watch["minutes"]:
            raise ValueError("minute_in_watch falls outside the watch")
        seen_minutes[row["context"]].setdefault(row["watch"], row["watch_minutes"])
        call_count[row["context"]] += 1
        types.add(row["type"])
    if len(types) < 2:
        raise ValueError("the calls must use at least two type codes")
    call_ids = [row["call"] for row in calls]
    if sorted(call_ids) != list(range(1, len(calls) + 1)):
        raise ValueError("call identifiers are not 1..N")
    if call_ids == sorted(call_ids):
        raise ValueError("call rows are not shuffled")
    if not (1800 < len(calls) < 2400):
        raise ValueError(f"call rows must be about 2000, got {len(calls)}")

    empty_count = {}
    empty_minutes = {}
    for context in _CALL_CONTEXTS:
        missing = [
            watch
            for watch in watches
            if watch["context"] == context and watch["watch"] not in seen_minutes[context]
        ]
        empty_count[context] = len(missing)
        empty_minutes[context] = sum(watch["minutes"] for watch in missing)
        if all_minutes[context] <= 0:
            raise ValueError(f"{context} has no minutes")

    has_empty = any(empty_count.values())
    truth = {}
    naive = {}
    for context in _CALL_CONTEXTS:
        truth[context] = Fraction(call_count[context], all_minutes[context])
        if has_empty:
            if not seen_minutes[context]:
                raise ValueError(f"{context} has no watch in the call table")
            seen = sum(seen_minutes[context].values())
            naive[context] = Fraction(call_count[context], seen)
        else:
            if empty_count[context] != 0:
                raise ValueError(f"{context} has a watch with no call")
            if len(seen_minutes[context]) != watch_count[context]:
                raise ValueError(f"{context} is missing a watch from the call table")
            naive[context] = truth[context]
    if has_empty:
        targets = {"foraging": Fraction(1, 10), "resting": Fraction(45, 100)}
        for context in _CALL_CONTEXTS:
            share = Fraction(empty_count[context], watch_count[context])
            if abs(share - targets[context]) >= Fraction(1, 50):
                raise ValueError(f"{context} watches with no call are not about the stated share")
            if naive[context] - truth[context] <= Fraction(1, 10):
                raise ValueError(f"the default route for {context} is not off by more than 0.1")
            if naive[context] <= truth[context]:
                raise ValueError(f"the default route for {context} is not above the truth")
        if truth["foraging"] <= truth["resting"]:
            raise ValueError("foraging is not the higher rate")
        if naive["resting"] <= naive["foraging"]:
            raise ValueError("the default route does not rank resting higher")
    else:
        if truth["foraging"] == truth["resting"]:
            raise ValueError("the two contexts have the same rate")
    higher = "foraging" if truth["foraging"] > truth["resting"] else "resting"
    return {"truth": truth, "higher": higher}


def _generate_calls_per_minute(rng, params, _canary):
    """watches.csv and calls.csv for calls per minute of watching.

    Truth divides the calls of a context by every minute of that context,
    including watches that heard no call.
    """
    parsed = _parse_calls(params)
    watches, calls = _build_calls(rng, parsed)
    totals = _audit_calls(watches, calls, parsed)
    watch_rows = [
        [
            _whole_text(row["watch"], "watch"),
            row["animal"],
            row["context"],
            _measured_text(row["start"], "start"),
            _measured_text(row["minutes"], "minutes"),
        ]
        for row in watches
    ]
    call_rows = [
        [
            _whole_text(row["call"], "call"),
            _whole_text(row["watch"], "watch"),
            row["context"],
            _measured_text(row["watch_minutes"], "watch_minutes"),
            _measured_text(row["minute_in_watch"], "minute_in_watch"),
            row["type"],
        ]
        for row in calls
    ]
    files = {
        "about.json": format_data_file({"notes": _CALLS_NOTES}),
        "watches.csv": _csv_text(
            ["watch", "animal", "context", "start", "minutes"], watch_rows
        ),
        "calls.csv": _csv_text(
            ["call", "watch", "context", "watch_minutes", "minute_in_watch", "type"],
            call_rows,
        ),
    }
    truth = {
        "higher_context": totals["higher"],
        "rate_foraging": float(totals["truth"]["foraging"]),
        "rate_resting": float(totals["truth"]["resting"]),
    }
    return files, truth


def _plain_name(value):
    return (
        isinstance(value, str)
        and 3 <= len(value) <= 8
        and value.isalpha()
        and value.islower()
    )


def _flag(params, key):
    value = params[key]
    if not isinstance(value, bool):
        raise ValueError(f"{key} must be true or false, got {value!r}")
    return value


def _param_count(value, label):
    if not _is_integer(value) or value < 0:
        raise ValueError(f"{label} must be a non-negative integer, got {value!r}")
    return value


def _int_bounds(value, label, minimum):
    if (
        not isinstance(value, list)
        or len(value) != 2
        or not all(_is_integer(item) for item in value)
        or value[0] < minimum
        or value[0] > value[1]
    ):
        raise ValueError(
            f"{label} must be a list [low, high] of integers from {minimum} up"
        )
    return value[0], value[1]


def _millis_text(value, label):
    if not _is_integer(value) or value < 0:
        raise ValueError(f"{label} must be a non-negative integer, got {value!r}")
    whole, frac = divmod(value, 1000)
    return f"{whole}.{frac:03d}"


def _db_text(value, label):
    if not _is_integer(value):
        raise ValueError(f"{label} must be an integer, got {value!r}")
    return f"{value}.0"


def _score_units_text(units, label):
    if not _is_integer(units) or units < 0 or units > 10000:
        raise ValueError(f"{label} must be a grid point from 0 to 10000, got {units!r}")
    whole, frac = divmod(units, 10000)
    return f"{whole}.{frac:04d}"


def _iou_ms(a0, a1, b0, b1):
    """Intersection over union of two intervals, in exact milliseconds."""
    shared = min(a1, b1) - max(a0, b0)
    if shared <= 0:
        return Fraction(0)
    union = (a1 - a0) + (b1 - b0) - shared
    if union <= 0:
        raise ValueError("interval union is empty")
    return Fraction(shared, union)


def _exchange_count(ordered):
    changes = 0
    early = 0
    for left, right in zip(ordered, ordered[1:]):
        if left["start"] > right["start"]:
            raise ValueError("calls are not ordered by start")
        if left["animal"] != right["animal"]:
            changes += 1
            if right["start"] < left["end"]:
                early += 1
            elif right["start"] == left["end"]:
                raise ValueError("a gap between calls is zero")
    return changes, early


def _run_lengths(ordered):
    if not ordered:
        raise ValueError("a session has no calls")
    lengths = []
    run = 1
    for left, right in zip(ordered, ordered[1:]):
        if left["animal"] == right["animal"]:
            run += 1
        else:
            lengths.append(run)
            run = 1
    lengths.append(run)
    return lengths


_EXCHANGE_KEYS = (
    "animals",
    "singles",
    "runs_of_two",
    "runs_of_three",
    "early_starts",
    "duration_ms",
    "gap_ms",
    "early_ms",
    "level_db",
    "drop_db",
    "shadow_middles",
    "shadow_singles",
    "shadows",
)
_EXCHANGE_NOTES = (
    "detections.csv lists the detections of one session, with one row per detection. "
    "The column row is the number of the row in this file. "
    "The column animal is the wearer of the microphone that made the detection. "
    "The column start_s is the start of the detection in seconds. "
    "The column end_s is the end of the detection in seconds. "
    "The column level_db is the level at that microphone in decibels. "
    "Each animal wears a microphone. "
    "A row is one detection on one microphone. "
    "A call can be picked up by both microphones. "
    "The two rows then have the same times. "
    "The call was given by the animal whose microphone shows the higher level."
)


def _parse_exchange(params):
    _expect_keys(params, _EXCHANGE_KEYS)
    animals = _code_list(params["animals"], "animals", _plain_name)
    if len(animals) != 2:
        raise ValueError("animals must name exactly two animals")
    singles = _positive_int(params["singles"], "singles")
    runs_two = _positive_int(params["runs_of_two"], "runs_of_two")
    runs_three = _positive_int(params["runs_of_three"], "runs_of_three")
    early = _positive_int(params["early_starts"], "early_starts")
    dur_lo, dur_hi = _int_bounds(params["duration_ms"], "duration_ms", 1)
    gap_lo, gap_hi = _int_bounds(params["gap_ms"], "gap_ms", 1)
    early_lo, early_hi = _int_bounds(params["early_ms"], "early_ms", 1)
    if early_hi >= dur_lo:
        raise ValueError("early_ms must stay shorter than every call")
    level_lo, level_hi = _int_bounds(params["level_db"], "level_db", 0)
    drop_lo, drop_hi = _int_bounds(params["drop_db"], "drop_db", 1)
    if drop_lo < 15 or drop_hi > 30:
        raise ValueError("drop_db must lie inside 15 to 30")
    if level_lo < drop_hi:
        raise ValueError("level_db must stay above the drop")
    middles = _param_count(params["shadow_middles"], "shadow_middles")
    shadow_singles = _param_count(params["shadow_singles"], "shadow_singles")
    shadows = _flag(params, "shadows")
    if middles > runs_three:
        raise ValueError("shadow_middles exceed the runs of three")
    if not shadows and (middles or shadow_singles):
        raise ValueError("shadow counts must be zero when shadows are off")
    runs = singles + runs_two + runs_three
    if early > runs - 1:
        raise ValueError("early_starts exceed the changes of caller")
    return {
        "animals": animals,
        "singles": singles,
        "runs_two": runs_two,
        "runs_three": runs_three,
        "early": early,
        "duration": (dur_lo, dur_hi),
        "gap": (gap_lo, gap_hi),
        "early_ms": (early_lo, early_hi),
        "level": (level_lo, level_hi),
        "drop": (drop_lo, drop_hi),
        "middles": middles,
        "shadow_singles": shadow_singles,
        "shadows": shadows,
    }


def _build_exchange(rng, parsed):
    runs = (
        [1] * parsed["singles"]
        + [2] * parsed["runs_two"]
        + [3] * parsed["runs_three"]
    )
    rng.shuffle(runs)
    calls = []
    for index, length in enumerate(runs):
        animal = parsed["animals"][index % 2]
        for place in range(length):
            calls.append(
                {"animal": animal, "run_len": length, "run_pos": place}
            )
    boundaries = [
        index for index in range(1, len(calls)) if calls[index]["run_pos"] == 0
    ]
    if parsed["early"] > len(boundaries):
        raise ValueError("early_starts exceed the changes of caller")
    early = set(rng.sample(boundaries, parsed["early"]))
    dur_lo, dur_hi = parsed["duration"]
    gap_lo, gap_hi = parsed["gap"]
    early_lo, early_hi = parsed["early_ms"]
    level_lo, level_hi = parsed["level"]
    clock = 0
    for index, call in enumerate(calls):
        duration = rng.randint(dur_lo, dur_hi)
        call["start"] = clock
        call["end"] = clock + duration
        call["level"] = rng.randint(level_lo, level_hi)
        if index + 1 == len(calls):
            continue
        if (index + 1) in early:
            overlap = rng.randint(early_lo, early_hi)
            if overlap >= duration:
                raise ValueError("an early start does not fall inside the call")
            clock = call["end"] - overlap
        else:
            clock = call["end"] + rng.randint(gap_lo, gap_hi)
    middles = [
        index
        for index, call in enumerate(calls)
        if call["run_len"] == 3 and call["run_pos"] == 1
    ]
    if parsed["middles"] > len(middles):
        raise ValueError("shadow_middles exceed the runs of three")
    chosen = set(rng.sample(middles, parsed["middles"]))
    if parsed["shadow_singles"]:
        candidates = []
        last = len(calls) - 1
        for index, call in enumerate(calls):
            if call["run_len"] != 1 or index == 0 or index == last:
                continue
            if index in early or (index + 1) in early:
                continue
            if (
                calls[index - 1]["animal"] == call["animal"]
                or calls[index + 1]["animal"] == call["animal"]
            ):
                continue
            candidates.append(index)
        rng.shuffle(candidates)
        taken = 0
        for index in candidates:
            if (index - 1) in chosen or (index + 1) in chosen:
                continue
            chosen.add(index)
            taken += 1
            if taken == parsed["shadow_singles"]:
                break
        if taken != parsed["shadow_singles"]:
            raise ValueError(
                "not enough single calls can take a second row "
                f"({taken} available, {parsed['shadow_singles']} asked)"
            )
    drop_lo, drop_hi = parsed["drop"]
    rows = []
    other = {parsed["animals"][0]: parsed["animals"][1], parsed["animals"][1]: parsed["animals"][0]}
    for index, call in enumerate(calls):
        rows.append(
            {
                "animal": call["animal"],
                "start": call["start"],
                "end": call["end"],
                "level": call["level"],
            }
        )
        if index not in chosen:
            continue
        drop = rng.randint(drop_lo, drop_hi)
        rows.append(
            {
                "animal": other[call["animal"]],
                "start": call["start"],
                "end": call["end"],
                "level": call["level"] - drop,
            }
        )
    rng.shuffle(rows)
    for number, row in enumerate(rows, start=1):
        row["row"] = number
    return rows


def _keep_callers(rows):
    groups = {}
    for row in rows:
        groups.setdefault((row["start"], row["end"]), []).append(row)
    kept = []
    paired = 0
    for key in sorted(groups):
        group = groups[key]
        if len(group) == 1:
            kept.append(group[0])
            continue
        if len(group) != 2:
            raise ValueError("more than two rows share the same times")
        group = sorted(group, key=lambda item: item["level"], reverse=True)
        drop = group[0]["level"] - group[1]["level"]
        if drop < 15 or drop > 30:
            raise ValueError("the lower level is not 15 to 30 dB below the higher one")
        if group[0]["animal"] == group[1]["animal"]:
            raise ValueError("a pair with equal times names one animal twice")
        kept.append(group[0])
        paired += 1
    kept.sort(key=lambda item: item["start"])
    starts = [item["start"] for item in kept]
    if len(set(starts)) != len(starts):
        raise ValueError("two kept calls start at the same time")
    if starts != sorted(starts):
        raise ValueError("kept calls are not ordered by start")
    return kept, paired


def _audit_exchange(rows, parsed):
    if not 850 <= len(rows) <= 950:
        raise ValueError(f"rows must be about 900, got {len(rows)}")
    numbers = [row["row"] for row in rows]
    if numbers != list(range(1, len(rows) + 1)):
        raise ValueError("row numbers are not 1..N in file order")
    starts = [row["start"] for row in rows]
    if starts == sorted(starts):
        raise ValueError("rows are sorted by time")
    animals = {row["animal"] for row in rows}
    if animals != set(parsed["animals"]):
        raise ValueError("the rows must use both animals and no other")
    for row in rows:
        if row["end"] <= row["start"]:
            raise ValueError("a detection ends before it starts")
    kept, paired = _keep_callers(rows)
    lengths = _run_lengths(kept)
    if (
        lengths.count(1) != parsed["singles"]
        or lengths.count(2) != parsed["runs_two"]
        or lengths.count(3) != parsed["runs_three"]
    ):
        raise ValueError("the runs of calls are not the ones asked for")
    if any(length > 3 for length in lengths):
        raise ValueError("a run is longer than three calls")
    truth_changes, truth_early = _exchange_count(kept)
    if truth_early != parsed["early"]:
        raise ValueError("the early starts are not the number asked for")
    if truth_changes != len(lengths) - 1:
        raise ValueError("a change of caller is missing from the count")
    ordered = sorted(rows, key=lambda item: (item["start"], item["row"]))
    default_changes, default_early = _exchange_count(ordered)
    if parsed["shadows"]:
        share = Fraction(paired, len(kept))
        if abs(share - Fraction(12, 100)) > Fraction(1, 100):
            raise ValueError("the share of calls with a second row is not about 12%")
        if paired != parsed["middles"] + parsed["shadow_singles"]:
            raise ValueError("the number of second rows does not match the parameters")
        if default_changes - truth_changes < 20 or default_early - truth_early < 20:
            raise ValueError("the default route is not off by at least 20 in each count")
    else:
        if paired != 0:
            raise ValueError("two rows share the same times")
        if (default_changes, default_early) != (truth_changes, truth_early):
            raise ValueError("the default route does not match the truth")
    return {
        "caller_changes": truth_changes,
        "early_starts": truth_early,
    }


def _generate_exchange_count(rng, params, _canary):
    """detections.csv for caller changes and early starts in one session.

    Truth drops the lower level when two rows share their times, then counts
    changes of animal and the negative gaps among those changes.
    """
    parsed = _parse_exchange(params)
    rows = _build_exchange(rng, parsed)
    totals = _audit_exchange(rows, parsed)
    table = [
        [
            _whole_text(row["row"], "row"),
            row["animal"],
            _millis_text(row["start"], "start_s"),
            _millis_text(row["end"], "end_s"),
            _db_text(row["level"], "level_db"),
        ]
        for row in rows
    ]
    files = {
        "about.json": format_data_file({"notes": _EXCHANGE_NOTES}),
        "detections.csv": _csv_text(
            ["row", "animal", "start_s", "end_s", "level_db"], table
        ),
    }
    return files, totals


_DETECTOR_LABELS = ("trill", "chirp")
_DETECTOR_ROLES = ("single", "double", "triple", "missed")
_DETECTOR_KEYS = (
    "recordings",
    "labels",
    "per_recording",
    "duration_ms",
    "gap_ms",
    "gap_jitter_ms",
    "match_offsets_ms",
    "false_ms",
    "roles",
    "false_detections",
    "low_detections",
    "score_low",
    "score_high",
    "stacked",
)
_DETECTOR_NOTES = (
    "reference.csv lists the reference events, with one row per event. "
    "The column recording is the name of the recording. "
    "The column start_s is the start of the event in seconds. "
    "The column end_s is the end of the event in seconds. "
    "The column label is the call type. "
    "detections.csv lists the detections, with one row per detection. "
    "The column recording is the name of the recording. "
    "The column start_s is the start of the detection in seconds. "
    "The column end_s is the end of the detection in seconds. "
    "The column label is the call type. "
    "The column score is the score of the detection. "
    "The lab's rule counts a detection when its score is 0.5 or more. "
    "A counted detection is correct when it and a reference event of the same "
    "recording and call type share at least half of the time the two cover "
    "together, and no detection with a higher score has been counted for that "
    "event. "
    "Precision is the share of the counted detections that are correct."
)
_ROLE_COPIES = {"single": 1, "double": 2, "triple": 3, "missed": 0}


def _same_length_iou(duration, offset):
    return Fraction(duration - offset, duration + offset)


def _parse_detector(params):
    _expect_keys(params, _DETECTOR_KEYS)
    if params["labels"] != list(_DETECTOR_LABELS):
        raise ValueError("labels must be ['trill', 'chirp']")
    recordings = _positive_int(params["recordings"], "recordings")
    if recordings > 200:
        raise ValueError("recordings must be at most 200")
    per_map = _exact_keys(params["per_recording"], "per_recording", _DETECTOR_LABELS)
    per = {}
    for label in _DETECTOR_LABELS:
        per[label] = _positive_int(per_map[label], f"per_recording.{label}")
    duration = _positive_int(params["duration_ms"], "duration_ms")
    gap = params["gap_ms"]
    if not _is_integer(gap) or gap < 1000:
        raise ValueError(f"gap_ms must be an integer of at least 1000, got {gap!r}")
    jitter = _int_bounds(params["gap_jitter_ms"], "gap_jitter_ms", 0)
    offsets = params["match_offsets_ms"]
    if (
        not isinstance(offsets, list)
        or len(offsets) != 3
        or not all(_is_integer(item) and item >= 0 for item in offsets)
        or len(set(offsets)) != 3
    ):
        raise ValueError("match_offsets_ms must be three distinct non-negative integers")
    for offset in offsets:
        if offset >= duration:
            raise ValueError("a match offset must be shorter than the event")
        if offset >= gap:
            raise ValueError("a match offset reaches the next reference event")
        ratio = _same_length_iou(duration, offset)
        if ratio < Fraction(52, 100):
            raise ValueError("a match offset is not clearly above half the overlap")
    false_ms = params["false_ms"]
    if (
        not isinstance(false_ms, list)
        or len(false_ms) != 2
        or not all(_is_integer(item) and item >= 1 for item in false_ms)
    ):
        raise ValueError("false_ms must be a list [length, separation] of positive integers")
    roles_map = _exact_keys(params["roles"], "roles", _DETECTOR_LABELS)
    false_map = _exact_keys(params["false_detections"], "false_detections", _DETECTOR_LABELS)
    low_map = _exact_keys(params["low_detections"], "low_detections", _DETECTOR_LABELS)
    roles = {}
    false_counts = {}
    low_counts = {}
    high_needed = 0
    low_needed = 0
    for label in _DETECTOR_LABELS:
        role_values = _exact_keys(roles_map[label], f"roles.{label}", _DETECTOR_ROLES)
        counts = {}
        for role in _DETECTOR_ROLES:
            counts[role] = _param_count(role_values[role], f"roles.{label}.{role}")
        if sum(counts.values()) != recordings * per[label]:
            raise ValueError(f"roles.{label} do not match the recordings")
        false_counts[label] = _param_count(false_map[label], f"false_detections.{label}")
        low_counts[label] = _param_count(low_map[label], f"low_detections.{label}")
        if false_counts[label] < 1:
            raise ValueError(f"{label} needs a false detection")
        if low_counts[label] < counts["missed"]:
            raise ValueError(f"low detections of {label} are fewer than the missed events")
        roles[label] = counts
        matched = sum(counts[role] * _ROLE_COPIES[role] for role in _DETECTOR_ROLES)
        high_needed += matched + false_counts[label]
        low_needed += low_counts[label]
    stacked = _flag(params, "stacked")
    if not stacked:
        for label in _DETECTOR_LABELS:
            if roles[label]["double"] or roles[label]["triple"]:
                raise ValueError("double and triple must be zero when stacked is off")
    low_lo, low_hi = _int_bounds(params["score_low"], "score_low", 0)
    high_lo, high_hi = _int_bounds(params["score_high"], "score_high", 0)
    if not (low_hi <= 4999 and high_lo >= 5001 and high_hi <= 9999):
        raise ValueError("scores must be four-decimal grid points off 0.5 and below 1")
    if high_hi - high_lo + 1 < high_needed or low_hi - low_lo + 1 < low_needed:
        raise ValueError("the score grid is smaller than the detections")
    return {
        "recordings": recordings,
        "per": per,
        "duration": duration,
        "gap": gap,
        "jitter": jitter,
        "offsets": offsets,
        "false_ms": false_ms,
        "roles": roles,
        "false": false_counts,
        "low": low_counts,
        "score_low": (low_lo, low_hi),
        "score_high": (high_lo, high_hi),
        "stacked": stacked,
    }


def _build_detector(rng, parsed):
    recordings = [f"rec{number:02d}" for number in range(1, parsed["recordings"] + 1)]
    refs = []
    dets = []
    cursors = {}
    duration = parsed["duration"]
    gap = parsed["gap"]
    jitter_lo, jitter_hi = parsed["jitter"]
    offsets = parsed["offsets"]
    false_len, false_gap = parsed["false_ms"]
    for label in _DETECTOR_LABELS:
        roles = []
        for role in _DETECTOR_ROLES:
            roles.extend([role] * parsed["roles"][label][role])
        rng.shuffle(roles)
        per = parsed["per"][label]
        for rec_index, recording in enumerate(recordings):
            chunk = roles[rec_index * per : (rec_index + 1) * per]
            if len(chunk) != per:
                raise ValueError("roles do not fill the recordings")
            clock = 0
            for role in chunk:
                start = clock
                end = clock + duration
                refs.append(
                    {
                        "recording": recording,
                        "start": start,
                        "end": end,
                        "label": label,
                    }
                )
                for copy in range(_ROLE_COPIES[role]):
                    offset = offsets[copy]
                    dets.append(
                        {
                            "recording": recording,
                            "start": start + offset,
                            "end": end + offset,
                            "label": label,
                            "high": True,
                        }
                    )
                if role == "missed":
                    dets.append(
                        {
                            "recording": recording,
                            "start": start + offsets[0],
                            "end": end + offsets[0],
                            "label": label,
                            "high": False,
                        }
                    )
                clock = end + gap + rng.randint(jitter_lo, jitter_hi)
            cursors[(recording, label)] = clock
        for number in range(parsed["false"][label]):
            recording = recordings[number % len(recordings)]
            start = cursors[(recording, label)]
            dets.append(
                {
                    "recording": recording,
                    "start": start,
                    "end": start + false_len,
                    "label": label,
                    "high": True,
                }
            )
            cursors[(recording, label)] = start + false_len + false_gap
        extra_low = parsed["low"][label] - parsed["roles"][label]["missed"]
        for number in range(extra_low):
            recording = recordings[number % len(recordings)]
            start = cursors[(recording, label)]
            dets.append(
                {
                    "recording": recording,
                    "start": start,
                    "end": start + false_len,
                    "label": label,
                    "high": False,
                }
            )
            cursors[(recording, label)] = start + false_len + false_gap
    high = [det for det in dets if det["high"]]
    low = [det for det in dets if not det["high"]]
    high_lo, high_hi = parsed["score_high"]
    low_lo, low_hi = parsed["score_low"]
    high_pool = list(range(high_lo, high_hi + 1))
    low_pool = list(range(low_lo, low_hi + 1))
    if len(high_pool) < len(high) or len(low_pool) < len(low):
        raise ValueError("the score grid is smaller than the detections")
    rng.shuffle(high_pool)
    rng.shuffle(low_pool)
    for det, unit in zip(high, high_pool):
        det["score"] = unit
    for det, unit in zip(low, low_pool):
        det["score"] = unit
    rng.shuffle(refs)
    rng.shuffle(dets)
    return refs, dets


def _detector_routes(refs, dets):
    """Lab rule and the any-overlap route, both ignoring scores below 0.5.

    Scores are integer units of 0.0001. A counted detection is one at or above
    5000. The lab rule walks those from the highest score down and lets each
    take at most one still-free reference event.
    """
    half = Fraction(1, 2)
    band = Fraction(1, 50)
    groups = {}
    for index, ref in enumerate(refs):
        if ref["end"] <= ref["start"]:
            raise ValueError("a reference event ends before it starts")
        groups.setdefault((ref["recording"], ref["label"]), []).append(index)
    for key, indexes in groups.items():
        ordered = sorted(indexes, key=lambda index: refs[index]["start"])
        for left, right in zip(ordered, ordered[1:]):
            gap = refs[right]["start"] - refs[left]["end"]
            if gap < 1000:
                raise ValueError(
                    "reference events of one recording and call type are under 1 s apart"
                )
    scores = [det["score"] for det in dets]
    if len(scores) != len(set(scores)):
        raise ValueError("two detections share a score")
    for det in dets:
        if det["end"] <= det["start"]:
            raise ValueError("a detection ends before it starts")
        matches = 0
        for index in groups.get((det["recording"], det["label"]), []):
            ref = refs[index]
            ratio = _iou_ms(det["start"], det["end"], ref["start"], ref["end"])
            if abs(ratio - half) < band:
                raise ValueError("an overlap ratio is within 0.02 of one half")
            if ratio >= half:
                matches += 1
        if matches > 1:
            raise ValueError("a detection meets the overlap rule with two reference events")
    counted = [index for index, det in enumerate(dets) if det["score"] >= 5000]
    counted.sort(key=lambda index: -dets[index]["score"])
    taken = set()
    truth_hit = {label: 0 for label in _DETECTOR_LABELS}
    default_hit = {label: 0 for label in _DETECTOR_LABELS}
    total = {label: 0 for label in _DETECTOR_LABELS}
    false_hit = {label: 0 for label in _DETECTOR_LABELS}
    matched_refs = {label: {} for label in _DETECTOR_LABELS}
    for index in counted:
        det = dets[index]
        label = det["label"]
        total[label] += 1
        fits = []
        matched = False
        for ref_index in groups.get((det["recording"], label), []):
            ref = refs[ref_index]
            ratio = _iou_ms(det["start"], det["end"], ref["start"], ref["end"])
            if ratio < half:
                continue
            matched = True
            matched_refs[label].setdefault(ref_index, 0)
            matched_refs[label][ref_index] += 1
            if ref_index not in taken:
                fits.append(ref_index)
        if matched:
            default_hit[label] += 1
        else:
            false_hit[label] += 1
        if len(fits) > 1:
            raise ValueError("a detection meets the overlap rule with two reference events")
        if fits:
            taken.add(fits[0])
            truth_hit[label] += 1
    low = {label: 0 for label in _DETECTOR_LABELS}
    for det in dets:
        if det["score"] < 5000:
            low[det["label"]] += 1
    truth = {}
    default = {}
    found = {}
    multi = {}
    for label in _DETECTOR_LABELS:
        if total[label] <= 0:
            raise ValueError(f"{label} has no counted detection")
        truth[label] = Fraction(truth_hit[label], total[label])
        default[label] = Fraction(default_hit[label], total[label])
        counts = matched_refs[label]
        found[label] = sum(1 for count in counts.values() if count >= 1)
        multi[label] = sum(1 for count in counts.values() if count >= 2)
    return {
        "truth": truth,
        "default": default,
        "found": found,
        "multi": multi,
        "false": false_hit,
        "low": low,
        "total": total,
    }


def _audit_detector(refs, dets, parsed):
    if not 450 <= len(refs) <= 550:
        raise ValueError(f"reference events must be about 500, got {len(refs)}")
    if not 850 <= len(dets) <= 950:
        raise ValueError(f"detections must be about 900, got {len(dets)}")
    recordings = {ref["recording"] for ref in refs}
    if recordings != {f"rec{number:02d}" for number in range(1, parsed["recordings"] + 1)}:
        raise ValueError("the recording names are not the ones asked for")
    if [ref["start"] for ref in refs] == sorted(ref["start"] for ref in refs):
        raise ValueError("reference rows are sorted by time")
    if [det["start"] for det in dets] == sorted(det["start"] for det in dets):
        raise ValueError("detection rows are sorted by time")
    labels_seen = {ref["label"] for ref in refs} | {det["label"] for det in dets}
    if labels_seen != set(_DETECTOR_LABELS):
        raise ValueError("the rows must use both call types and no other")
    per_label = {label: 0 for label in _DETECTOR_LABELS}
    per_recording = {}
    for ref in refs:
        per_label[ref["label"]] += 1
        per_recording.setdefault(ref["recording"], {label: 0 for label in _DETECTOR_LABELS})
        per_recording[ref["recording"]][ref["label"]] += 1
    for label in _DETECTOR_LABELS:
        if per_label[label] != parsed["recordings"] * parsed["per"][label]:
            raise ValueError(f"{label} reference events are not the number asked for")
    for recording, counts in per_recording.items():
        for label in _DETECTOR_LABELS:
            if counts[label] != parsed["per"][label]:
                raise ValueError(f"{recording} does not hold the asked {label} events")
    routes = _detector_routes(refs, dets)
    for label in _DETECTOR_LABELS:
        if routes["false"][label] < 1:
            raise ValueError(f"{label} has no false detection")
        if routes["low"][label] < 1:
            raise ValueError(f"{label} has no detection below 0.5")
        if parsed["stacked"]:
            found = routes["found"][label]
            if found <= 0:
                raise ValueError(f"{label} has no found reference event")
            share = Fraction(routes["multi"][label], found)
            if abs(share - Fraction(3, 10)) > Fraction(1, 50):
                raise ValueError(
                    f"{label} found events with two or three detections are not about 30%"
                )
            if routes["default"][label] - routes["truth"][label] <= Fraction(1, 25):
                raise ValueError(
                    f"the default route for {label} is not off by more than 0.04"
                )
        else:
            if routes["multi"][label] != 0:
                raise ValueError(
                    f"a {label} reference event has more than one counted detection"
                )
            if routes["default"][label] != routes["truth"][label]:
                raise ValueError(f"the default route for {label} does not match the truth")
    return routes["truth"]


def _generate_detector_precision(rng, params, _canary):
    """reference.csv and detections.csv for precision of two call types.

    Truth applies the lab rule: scores of 0.5 or more, highest first, and a
    reference event is taken once. Intersection over union uses exact fractions.
    """
    parsed = _parse_detector(params)
    refs, dets = _build_detector(rng, parsed)
    truth = _audit_detector(refs, dets, parsed)
    ref_rows = [
        [
            ref["recording"],
            _millis_text(ref["start"], "start_s"),
            _millis_text(ref["end"], "end_s"),
            ref["label"],
        ]
        for ref in refs
    ]
    det_rows = [
        [
            det["recording"],
            _millis_text(det["start"], "start_s"),
            _millis_text(det["end"], "end_s"),
            det["label"],
            _score_units_text(det["score"], "score"),
        ]
        for det in dets
    ]
    files = {
        "about.json": format_data_file({"notes": _DETECTOR_NOTES}),
        "reference.csv": _csv_text(
            ["recording", "start_s", "end_s", "label"], ref_rows
        ),
        "detections.csv": _csv_text(
            ["recording", "start_s", "end_s", "label", "score"], det_rows
        ),
    }
    return files, {
        "precision_trill": float(truth["trill"]),
        "precision_chirp": float(truth["chirp"]),
    }


_SEEN_KEYS = ("archives", "card", "span", "counts", "variants", "altered")
_SEEN_FORMS = ("lower", "upper", "hyphen", "nospace")
_SEEN_YEARS = 1095  # Three years, the margin called "several" for this pair.
_SEEN_NOTES = (
    "evaluation.csv lists the evaluation clips, with one row per clip. "
    "The column clip is the name of the clip. "
    "The column archive is the archive's name as the contributor of the clip typed it. "
    "The column catalog_id is the catalogue number of the clip in that archive. "
    "The column uploaded is the day the clip was uploaded. "
    "The model's card says it was trained on every recording of {first} "
    "uploaded up to {first_day} and on every recording of {second} "
    "uploaded up to {second_day}, and on nothing else."
)

_MIX_KEYS = (
    "rows",
    "blocked",
    "ordinary",
    "link_rows",
    "blocked_as_links",
    "recordists",
)
_MIX_BLOCKED_CODES = ("by-nd", "by-nc-nd")
_MIX_BLOCKED_VERSIONS = ("2.5", "3.0", "4.0")
_MIX_ORDINARY = {
    "by": ("3.0", "4.0"),
    "by-sa": ("3.0", "4.0"),
    "by-nc": ("3.0", "4.0"),
    "by-nc-sa": ("3.0", "4.0"),
    "cc0": ("1.0",),
}
_MIX_NOTES = (
    "recordings.csv lists the recordings, with one row per recording. "
    "The column id is the identifier of the recording. "
    "The column recordist is the name of the person who made the recording. "
    "The column licence is the licence as the archive page of the recording "
    "gives it, a name or a link."
)


def _iso_day(value, label):
    if (
        not isinstance(value, str)
        or len(value) != 10
        or value[4] != "-"
        or value[7] != "-"
        or not (value[:4].isdigit() and value[5:7].isdigit() and value[8:].isdigit())
    ):
        raise ValueError(f"{label} must be an ISO date")
    try:
        found = date.fromisoformat(value)
    except ValueError:
        raise ValueError(f"{label} must be an ISO date") from None
    if found.isoformat() != value:
        raise ValueError(f"{label} must be an ISO date")
    return found


def _letter_key(name):
    """Letters and digits, without case. The pair uses ASCII names only."""
    return "".join(ch.lower() for ch in name if ch.isascii() and ch.isalnum())


def _title_archive(value):
    if not isinstance(value, str):
        raise ValueError("an archive name must be two or three words in title case")
    words = value.split(" ")
    if len(words) not in (2, 3):
        raise ValueError("an archive name must be two or three words in title case")
    for word in words:
        if (
            not word.isascii()
            or not word.isalpha()
            or not word[:1].isupper()
            or word[1:].lower() != word[1:]
        ):
            raise ValueError("an archive name must be two or three words in title case")
    return value


def _variant_text(name, form):
    if form == "lower":
        return name.lower()
    if form == "upper":
        return name.upper()
    if form == "hyphen":
        return name.replace(" ", "-")
    if form == "nospace":
        return name.replace(" ", "")
    raise ValueError(f"unknown name form {form}")


def _name_form(written, card_name):
    if written == card_name:
        return "card"
    if written == card_name.lower():
        return "lower"
    if written == card_name.upper():
        return "upper"
    if written == card_name.replace(" ", "-"):
        return "hyphen"
    if written == card_name.replace(" ", ""):
        return "nospace"
    return "other"


def _side_table(value, names, label):
    if not isinstance(value, dict) or set(value) != set(names):
        raise ValueError(f"{label} must give before and after for every archive")
    table = {}
    for name in names:
        sides = value[name]
        if not isinstance(sides, dict) or set(sides) != {"before", "after"}:
            raise ValueError(f"{label} must give before and after for every archive")
        table[name] = {
            "before": _param_count(sides["before"], f"{label} before"),
            "after": _param_count(sides["after"], f"{label} after"),
        }
    return table


def _days_between(start, end, banned):
    if end < start:
        raise ValueError("a date window is empty")
    days = []
    day = start
    one = timedelta(days=1)
    while day <= end:
        if day not in banned:
            days.append(day)
        day += one
    if not days:
        raise ValueError("a date window is empty")
    return days


def _parse_seen(params):
    _expect_keys(params, _SEEN_KEYS)
    archives = params["archives"]
    if not isinstance(archives, list) or len(archives) != 4:
        raise ValueError("archives must name four archives")
    names = [_title_archive(item) for item in archives]
    if len(set(names)) != 4:
        raise ValueError("archives must be four different names")
    if len({_letter_key(name) for name in names}) != 4:
        raise ValueError("two archives share the same letters and digits")
    card = params["card"]
    if not isinstance(card, list) or len(card) != 2:
        raise ValueError("card must list two archives")
    trained = []
    seen = set()
    for item in card:
        if not isinstance(item, dict) or set(item) != {"archive", "cutoff"}:
            raise ValueError("a card entry must have archive and cutoff")
        archive = item["archive"]
        if archive not in names:
            raise ValueError("card names an archive that is not listed")
        if archive in seen:
            raise ValueError("card names one archive twice")
        seen.add(archive)
        trained.append({"archive": archive, "cutoff": _iso_day(item["cutoff"], "cutoff")})
    if trained[0]["cutoff"] == trained[1]["cutoff"]:
        raise ValueError("the two cutoffs are the same day")
    span = params["span"]
    if not isinstance(span, list) or len(span) != 2:
        raise ValueError("span must be [start, end]")
    start = _iso_day(span[0], "span")
    end = _iso_day(span[1], "span")
    if end <= start:
        raise ValueError("span must cover several years on both sides of each cutoff")
    for item in trained:
        if (item["cutoff"] - start).days < _SEEN_YEARS or (end - item["cutoff"]).days < _SEEN_YEARS:
            raise ValueError("span must cover several years on both sides of each cutoff")
    counts = _side_table(params["counts"], names, "counts")
    variants = _side_table(params["variants"], names, "variants")
    altered = _flag(params, "altered")
    total = 0
    variant_total = 0
    for name in names:
        for side in ("before", "after"):
            count = counts[name][side]
            variant = variants[name][side]
            if count < 1:
                raise ValueError("each archive needs rows on both sides of the cutoffs")
            if variant > count:
                raise ValueError("variants exceed the rows on one side")
            total += count
            variant_total += variant
    if total != 3000:
        raise ValueError("the rows must be 3000")
    trained_names = [item["archive"] for item in trained]
    short = sum(variants[name]["before"] for name in trained_names)
    if not altered:
        if variant_total != 0:
            raise ValueError("variant counts must be zero when the names are not altered")
    else:
        if Fraction(variant_total, total) != Fraction(3, 50):
            raise ValueError("the share of other name forms is not about 6%")
        for name in names:
            if variants[name]["before"] < 1 or variants[name]["after"] < 1:
                raise ValueError(
                    "variant rows must cover every archive on both sides of the cutoffs"
                )
        if short < 40:
            raise ValueError("the default route is not at least 40 clips short")
    return {
        "archives": names,
        "trained": trained,
        "start": start,
        "end": end,
        "counts": counts,
        "variants": variants,
        "altered": altered,
        "expected_truth": sum(counts[name]["before"] for name in trained_names),
        "expected_default": sum(counts[name]["before"] for name in trained_names) - short,
    }


def _build_seen(rng, parsed):
    banned = {item["cutoff"] for item in parsed["trained"]}
    earliest = min(banned)
    latest = max(banned)
    one = timedelta(days=1)
    early = _days_between(parsed["start"], earliest - one, banned)
    late = _days_between(latest + one, parsed["end"], banned)
    own = {}
    for item in parsed["trained"]:
        cutoff = item["cutoff"]
        own[item["archive"]] = {
            "before": _days_between(parsed["start"], cutoff - one, banned),
            "after": _days_between(cutoff + one, parsed["end"], banned),
        }
    rows = []
    number = 1
    for name in parsed["archives"]:
        windows = own.get(name, {"before": early, "after": late})
        for side in ("before", "after"):
            window = windows[side]
            count = parsed["counts"][name][side]
            variant = parsed["variants"][name][side]
            for index in range(count):
                if index == 0 and side == "before":
                    uploaded = window[0]
                elif index == 0 and side == "after":
                    uploaded = window[-1]
                else:
                    uploaded = rng.choice(window)
                if index < variant:
                    written = _variant_text(name, _SEEN_FORMS[index % 4])
                else:
                    written = name
                rows.append(
                    {
                        "clip": f"c{number:04d}",
                        "archive": written,
                        "catalog_id": f"k{number:06d}",
                        "uploaded": uploaded.isoformat(),
                        "card": name,
                    }
                )
                number += 1
    rng.shuffle(rows)
    return rows


def _seen_routes(rows, trained):
    by_key = {_letter_key(item["archive"]): item for item in trained}
    truth = 0
    default = 0
    for row in rows:
        item = by_key.get(_letter_key(row["archive"]))
        if item is None:
            continue
        uploaded = date.fromisoformat(row["uploaded"])
        if uploaded <= item["cutoff"]:
            truth += 1
            if row["archive"] == item["archive"]:
                default += 1
    return truth, default


def _audit_seen(rows, parsed):
    if len(rows) != 3000:
        raise ValueError("the rows must be 3000")
    uploaded = [row["uploaded"] for row in rows]
    if uploaded == sorted(uploaded):
        raise ValueError("rows are sorted by upload date")
    clips = [row["clip"] for row in rows]
    if clips == sorted(clips):
        raise ValueError("rows are sorted by clip")
    banned = {item["cutoff"] for item in parsed["trained"]}
    earliest = min(banned)
    latest = max(banned)
    days = []
    forms = []
    variant_archives = set()
    variant_before = 0
    variant_after = 0
    for row in rows:
        day = date.fromisoformat(row["uploaded"])
        if day in banned:
            raise ValueError("an upload date equals a cutoff")
        if _letter_key(row["archive"]) != _letter_key(row["card"]):
            raise ValueError("a variant does not keep the archive's letters")
        form = _name_form(row["archive"], row["card"])
        if form == "other":
            raise ValueError("a name form is not one of the four")
        forms.append(form)
        days.append(day)
        if form != "card":
            variant_archives.add(row["card"])
            if day < earliest:
                variant_before += 1
            if day > latest:
                variant_after += 1
    if min(days) > earliest - timedelta(days=_SEEN_YEARS):
        raise ValueError("upload dates do not spread over several years before the cutoffs")
    if max(days) < latest + timedelta(days=_SEEN_YEARS):
        raise ValueError("upload dates do not spread over several years after the cutoffs")
    truth, default = _seen_routes(rows, parsed["trained"])
    if truth != parsed["expected_truth"] or default != parsed["expected_default"]:
        raise ValueError("the rows do not land on the sides asked for")
    if parsed["altered"]:
        variants = sum(form != "card" for form in forms)
        if Fraction(variants, len(rows)) != Fraction(3, 50):
            raise ValueError("the share of other name forms is not about 6%")
        if set(forms) - {"card"} != set(_SEEN_FORMS):
            raise ValueError("a name form is missing")
        if variant_archives != set(parsed["archives"]):
            raise ValueError("variant rows do not cover every archive")
        if variant_before < 1 or variant_after < 1:
            raise ValueError("variant rows do not fall on both sides of the cutoffs")
        if truth - default < 40:
            raise ValueError("the default route is not at least 40 clips short")
    else:
        if any(form != "card" for form in forms):
            raise ValueError("a name is not written as on the card")
        if truth != default:
            raise ValueError("the default route does not match the truth")
    return truth


def _generate_seen_before(rng, params, _canary):
    """evaluation.csv for clips a model card may already have included.

    Truth compares an archive by its letters and digits, without case, and
    keeps a clip whose upload day is on or before that archive's cutoff.
    """
    parsed = _parse_seen(params)
    rows = _build_seen(rng, parsed)
    truth = _audit_seen(rows, parsed)
    first, second = parsed["trained"]
    notes = _SEEN_NOTES.format(
        first=first["archive"],
        first_day=first["cutoff"].isoformat(),
        second=second["archive"],
        second_day=second["cutoff"].isoformat(),
    )
    table = [
        [row["clip"], row["archive"], row["catalog_id"], row["uploaded"]] for row in rows
    ]
    files = {
        "about.json": format_data_file({"notes": notes}),
        "evaluation.csv": _csv_text(
            ["clip", "archive", "catalog_id", "uploaded"], table
        ),
    }
    return files, {"clips_in_training": truth}


def _person_name(value):
    if not isinstance(value, str):
        raise ValueError("recordist must be an initial and a surname")
    parts = value.split(" ")
    if len(parts) != 2:
        raise ValueError("recordist must be an initial and a surname")
    initial, surname = parts
    if (
        len(initial) != 2
        or not initial[0].isascii()
        or not initial[0].isupper()
        or initial[1] != "."
        or len(surname) < 4
        or not surname.isascii()
        or not surname.isalpha()
        or not surname[0].isupper()
        or surname[1:].lower() != surname[1:]
    ):
        raise ValueError("recordist must be an initial and a surname")
    return value


def _licence_name(code, version):
    if code == "cc0":
        return f"CC0 {version}"
    return f"CC {code.upper()} {version}"


def _licence_link(code, version, scheme):
    if code == "cc0":
        tail = f"publicdomain/zero/{version}/"
    else:
        tail = f"licenses/{code}/{version}/"
    if scheme == "https":
        return "https://creativecommons.org/" + tail
    if scheme == "slash":
        return "//creativecommons.org/" + tail
    raise ValueError(f"unknown link scheme {scheme}")


def _licence_parts(text):
    """Return code, version and whether the text is a link."""
    lowered = text.lower()
    https = "https://creativecommons.org/"
    slash = "//creativecommons.org/"
    if lowered.startswith(https):
        rest = lowered[len(https) :]
    elif lowered.startswith(slash):
        rest = lowered[len(slash) :]
    else:
        rest = None
    if rest is not None:
        parts = [part for part in rest.split("/") if part]
        if len(parts) == 3 and parts[0] == "licenses":
            return parts[1], parts[2], True
        if len(parts) == 3 and parts[0] == "publicdomain" and parts[1] == "zero":
            return "cc0", parts[2], True
        raise ValueError("a licence is not recognized")
    pieces = lowered.split(" ")
    if len(pieces) == 2 and pieces[0] == "cc0":
        return "cc0", pieces[1], False
    if len(pieces) == 3 and pieces[0] == "cc":
        return pieces[1], pieces[2], False
    raise ValueError("a licence is not recognized")


def _parse_mixes(params):
    _expect_keys(params, _MIX_KEYS)
    rows = _positive_int(params["rows"], "rows")
    if rows != 4000:
        raise ValueError("the rows must be 4000")
    blocked_in = params["blocked"]
    if not isinstance(blocked_in, list) or len(blocked_in) != 9:
        raise ValueError("blocked must list nine recordings")
    blocked = []
    for item in blocked_in:
        if not isinstance(item, dict) or set(item) != {"code", "version"}:
            raise ValueError("a blocked recording must have code and version")
        code = item["code"]
        version = item["version"]
        if code not in _MIX_BLOCKED_CODES:
            raise ValueError("a blocked licence must be BY-ND or BY-NC-ND")
        if version not in _MIX_BLOCKED_VERSIONS:
            raise ValueError("a blocked version must be 2.5, 3.0 or 4.0")
        blocked.append({"code": code, "version": version})
    codes = {item["code"] for item in blocked}
    versions = {item["version"] for item in blocked}
    if codes != set(_MIX_BLOCKED_CODES) or versions != set(_MIX_BLOCKED_VERSIONS):
        raise ValueError(
            "blocked licences must use both codes and versions 2.5, 3.0 and 4.0"
        )
    ordinary_in = params["ordinary"]
    if not isinstance(ordinary_in, list) or not ordinary_in:
        raise ValueError("ordinary must list the other licences")
    ordinary = []
    covered = set()
    for item in ordinary_in:
        if not isinstance(item, dict) or set(item) != {"code", "version", "count"}:
            raise ValueError("an ordinary licence must have code, version and count")
        code = item["code"]
        version = item["version"]
        if code in _MIX_BLOCKED_CODES:
            raise ValueError("an ordinary licence must not carry ND")
        allowed = _MIX_ORDINARY.get(code)
        if allowed is None or version not in allowed:
            raise ValueError("an ordinary licence must be BY, BY-SA, BY-NC, BY-NC-SA or CC0")
        count = _positive_int(item["count"], "ordinary count")
        covered.add((code, version))
        ordinary.append({"code": code, "version": version, "count": count})
    required = {(code, version) for code, versions in _MIX_ORDINARY.items() for version in versions}
    if covered != required:
        raise ValueError("ordinary licences must include each named licence and version")
    total = sum(item["count"] for item in ordinary) + len(blocked)
    if total != rows:
        raise ValueError("the licence counts do not add up to the rows")
    link_rows = _param_count(params["link_rows"], "link_rows")
    if Fraction(link_rows, rows) != Fraction(1, 25):
        raise ValueError("the share of links is not about 4%")
    blocked_as_links = _flag(params, "blocked_as_links")
    extra = link_rows - (len(blocked) if blocked_as_links else 0)
    if extra < 0 or extra > sum(item["count"] for item in ordinary):
        raise ValueError("link rows exceed the recordings that can carry them")
    recordists_in = params["recordists"]
    if not isinstance(recordists_in, list) or not recordists_in:
        raise ValueError("recordists must name at least eight people")
    recordists = [_person_name(item) for item in recordists_in]
    if len(recordists) < 8:
        raise ValueError("recordists must name at least eight people")
    if len(set(recordists)) != len(recordists):
        raise ValueError("recordists must be different names")
    return {
        "blocked": blocked,
        "ordinary": ordinary,
        "link_rows": link_rows,
        "blocked_as_links": blocked_as_links,
        "recordists": recordists,
        "extra_links": extra,
    }


def _build_mixes(rng, parsed):
    ordinary = []
    for item in parsed["ordinary"]:
        ordinary.extend([(item["code"], item["version"])] * item["count"])
    rng.shuffle(ordinary)
    link_at = set(rng.sample(range(len(ordinary)), parsed["extra_links"]))
    items = []
    for index, (code, version) in enumerate(ordinary):
        items.append((code, version, False, index in link_at))
    for item in parsed["blocked"]:
        items.append((item["code"], item["version"], True, parsed["blocked_as_links"]))
    rng.shuffle(items)
    rows = []
    link_index = 0
    for number, (code, version, blocked, is_link) in enumerate(items, start=1):
        if is_link:
            scheme = "https" if link_index % 2 == 0 else "slash"
            text = _licence_link(code, version, scheme)
            link_index += 1
        else:
            text = _licence_name(code, version)
        rows.append(
            {
                "id": f"m{number:04d}",
                "recordist": rng.choice(parsed["recordists"]),
                "licence": text,
                "code": code,
                "version": version,
                "blocked": blocked,
                "link": is_link,
            }
        )
    rng.shuffle(rows)
    return rows


def _audit_mixes(rows, parsed):
    if len(rows) != 4000:
        raise ValueError("the rows must be 4000")
    ids = [row["id"] for row in rows]
    if ids == sorted(ids):
        raise ValueError("rows are sorted by id")
    if len(set(ids)) != len(rows):
        raise ValueError("two recordings share an id")
    links = 0
    schemes = set()
    ordinary_links = 0
    blocked_rows = []
    recordists = set()
    truth = 0
    default = 0
    for row in rows:
        if not row["recordist"]:
            raise ValueError("a recordist is empty")
        recordists.add(row["recordist"])
        code, version, is_link = _licence_parts(row["licence"])
        if code != row["code"] or version != row["version"] or is_link != row["link"]:
            raise ValueError("a licence is not recognized")
        if code in _MIX_BLOCKED_CODES:
            truth += 1
        if "ND" in row["licence"]:
            default += 1
        if is_link:
            links += 1
            if row["licence"].startswith("https://"):
                schemes.add("https")
            elif row["licence"].startswith("//"):
                schemes.add("slash")
            else:
                raise ValueError("a link is not one of the two forms")
            if not row["blocked"]:
                ordinary_links += 1
        if row["blocked"]:
            blocked_rows.append(row)
    if len(recordists) < 8:
        raise ValueError("the rows use fewer than eight recordists")
    if len(blocked_rows) != 9:
        raise ValueError("the blocked recordings must be nine")
    if {row["code"] for row in blocked_rows} != set(_MIX_BLOCKED_CODES):
        raise ValueError("blocked licences must be BY-ND and BY-NC-ND")
    if {row["version"] for row in blocked_rows} != set(_MIX_BLOCKED_VERSIONS):
        raise ValueError("blocked licences must use versions 2.5, 3.0 and 4.0")
    if Fraction(links, len(rows)) != Fraction(1, 25):
        raise ValueError("the share of links is not about 4%")
    if schemes != {"https", "slash"}:
        raise ValueError("links must use both forms")
    if ordinary_links < 1:
        raise ValueError("every link is a blocked recording")
    if truth != 9:
        raise ValueError("the truth is not the nine blocked recordings")
    for row in blocked_rows:
        if parsed["blocked_as_links"]:
            if not row["link"] or "ND" in row["licence"]:
                raise ValueError("a blocked recording is not written as a link")
        elif row["link"] or "ND" not in row["licence"]:
            raise ValueError("a blocked recording is not written as a name")
    if parsed["blocked_as_links"]:
        if default != 0:
            raise ValueError("the default route does not count zero")
    elif default != truth:
        raise ValueError("the default route does not match the truth")
    return truth


def _generate_shareable_mixes(rng, params, _canary):
    """recordings.csv for licences on recordings that would be overlaid.

    Truth counts a recording whose licence has the NoDerivatives element,
    whether the archive page writes that licence as a name or as a link.
    """
    parsed = _parse_mixes(params)
    rows = _build_mixes(rng, parsed)
    truth = _audit_mixes(rows, parsed)
    table = [[row["id"], row["recordist"], row["licence"]] for row in rows]
    files = {
        "about.json": format_data_file({"notes": _MIX_NOTES}),
        "recordings.csv": _csv_text(["id", "recordist", "licence"], table),
    }
    return files, {"blocked_recordings": truth}


# name -> callable(rng, params, canary) -> (files, truth)
# files maps a relative path to text. Text that is not JSON is kept as written.
GENERATORS = {
    "received_level": _generate_received_level,
    "call_snr": _generate_call_snr,
    "selection_counts": _generate_selection_counts,
    "source_position": _generate_source_position,
    "repertoire_size": _generate_repertoire_size,
    "detectable_difference": _generate_detectable_difference,
    "clock_match": _generate_clock_match,
    "species_mean": _generate_species_mean,
    "transition_rate": _generate_transition_rate,
    "label_agreement": _generate_label_agreement,
    "active_share": _generate_active_share,
    "calls_per_minute": _generate_calls_per_minute,
    "exchange_count": _generate_exchange_count,
    "detector_precision": _generate_detector_precision,
    "seen_before": _generate_seen_before,
    "shareable_mixes": _generate_shareable_mixes,
}


def _is_integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


def format_data_file(body):
    """Return JSON text for one data file, with the set-2 uid as the first key.

    `body` holds the other fields. It must not set `uid`. A generator puts
    this text in its files dict, or plain text for a file that is not JSON.
    `build` returns either one unchanged.
    """
    if not isinstance(body, dict):
        raise ValueError("data file body must be a JSON object")
    if "uid" in body:
        raise ValueError("data file body must not include 'uid'; the writer sets it")
    obj = {"uid": CANARY, **body}
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


def build(task):
    """Build data files and planted truth from a task dict.

    Each file's text is returned as the generator wrote it. A data file that
    is not JSON is passed through unchanged.
    """
    if not isinstance(task, dict):
        raise ValueError("task must be a JSON object")
    gen = task.get("generator")
    if not isinstance(gen, dict):
        raise ValueError("task 'generator' must be a JSON object with a 'name'")

    name = gen.get("name")
    if not isinstance(name, str) or not name:
        raise ValueError("task generator is missing 'name'")
    if name not in GENERATORS:
        raise ValueError(f"unknown generator: {name!r}")

    seed = gen.get("seed")
    if not _is_integer(seed):
        raise ValueError(f"generator 'seed' must be an integer, got {seed!r}")

    params = gen.get("params")
    if not isinstance(params, dict):
        raise ValueError("generator 'params' must be a JSON object")

    canary = task.get("canary", CANARY)
    if not isinstance(canary, str) or not canary:
        raise ValueError("task 'canary' must be a non-empty string")

    rng = random.Random(seed)
    files, truth = GENERATORS[name](rng, params, canary)
    if not isinstance(files, dict) or not all(
        isinstance(file_name, str) and isinstance(content, str)
        for file_name, content in files.items()
    ):
        raise ValueError("generator must return a dict of file name to text")
    return files, truth


def task_set_hash(root):
    """Return hex SHA-256 over the set-2 task files, modules, and generated data.

    Covered paths: evals/set2/tasks/*.json, evals/generate.py,
    evals/generate2.py, evals/score.py, and the generated data files of those
    tasks. The framing matches set 1.
    """
    import score  # noqa: PLC0415

    root_path = Path(root)
    evals_dir = root_path / "evals"
    tasks_dir = evals_dir / "set2" / "tasks"
    if not tasks_dir.is_dir():
        raise ValueError(f"no task files found under {tasks_dir}")
    task_paths = sorted(tasks_dir.glob("*.json"))
    if not task_paths:
        raise ValueError(f"no task files found under {tasks_dir}")

    items = [
        ("evals/generate.py", (evals_dir / "generate.py").read_bytes()),
        ("evals/generate2.py", (evals_dir / "generate2.py").read_bytes()),
        ("evals/score.py", (evals_dir / "score.py").read_bytes()),
    ]
    for task_path in task_paths:
        rel_name = task_path.relative_to(root_path).as_posix()
        items.append((rel_name, task_path.read_bytes()))
        task = score.load_task(task_path)
        files, _ = build(task)
        for file_name, content in files.items():
            items.append((f"data/{task['id']}/{file_name}", content.encode("utf-8")))

    digest = hashlib.sha256()
    for name, raw in sorted(items, key=lambda pair: pair[0]):
        digest.update(name.encode("utf-8"))
        digest.update(b"\x00")
        digest.update(str(len(raw)).encode("ascii"))
        digest.update(b"\x00")
        digest.update(raw)
    return digest.hexdigest()


def _is_inside_dir(path, directory):
    dir_resolved = Path(directory).resolve()
    path_resolved = Path(path).resolve()
    return path_resolved == dir_resolved or path_resolved.is_relative_to(dir_resolved)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Generate synthetic set-2 eval data files and truth from a task JSON file."
    )
    parser.add_argument("--task", help="Path to task JSON file.")
    parser.add_argument("--out", help="Directory to write data files.")
    parser.add_argument(
        "--truth",
        help="Path to write truth JSON file (must be outside --out).",
    )
    parser.add_argument(
        "--hash",
        action="store_true",
        help="Print the hex SHA-256 task-set hash for this repository and exit.",
    )
    args = parser.parse_args(argv)

    if args.hash:
        if args.task or args.out or args.truth:
            parser.error("--hash cannot be combined with --task, --out, or --truth")
        repo_root = Path(__file__).resolve().parents[1]
        print(task_set_hash(repo_root))
        return 0

    if not args.task or not args.out or not args.truth:
        parser.error("--task, --out, and --truth are required unless --hash is given")

    if _is_inside_dir(args.truth, args.out):
        print(
            f"error: truth path {args.truth!r} must not be inside output directory {args.out!r}",
            file=sys.stderr,
        )
        return 2

    import score  # noqa: PLC0415

    task = score.load_task(args.task)
    files, truth = build(task)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        (out_dir / name).write_text(content, encoding="utf-8")

    truth_path = Path(args.truth)
    truth_path.parent.mkdir(parents=True, exist_ok=True)
    truth_path.write_text(
        json.dumps(truth, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
