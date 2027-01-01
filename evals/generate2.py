"""Generate synthetic eval data files and planted truth for task set 2.

Usage:
    python3 evals/generate2.py --task TASK.json --out DIR --truth TRUTH.json
    python3 evals/generate2.py --hash
"""

import argparse
import hashlib
import json
import math
import random
import statistics
import sys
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
