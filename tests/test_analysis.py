"""Measurements of signals whose right answer is known beforehand."""

import numpy as np
import pytest

from cli_daw import analysis as an

RATE = 48000


def sine(hz, amplitude=1.0, seconds=1.0, rate=RATE, phase=0.0):
    return amplitude * np.sin(2 * np.pi * hz * np.arange(round(seconds * rate)) / rate + phase)


def two(left, right=None):
    return np.stack([left, left if right is None else right], 1)


@pytest.mark.parametrize("rate", an.RATES)
def test_a_full_sine_has_its_known_level(rate):
    facts, frames = an.measure(sine(1000, rate=rate)[:, None], rate)
    channel = facts["channels"][0]
    assert channel["peak_dbfs"] == pytest.approx(0, abs=0.01) and channel["rms_dbfs"] == pytest.approx(-3.0103, abs=0.001)
    assert channel["crest_db"] == pytest.approx(3.0103, abs=0.01) and abs(channel["dc"]) < 1e-9
    for f in frames.values():
        assert f.total[f.full].mean() == pytest.approx(0.5, rel=2e-3)


@pytest.mark.parametrize("branch", an.BRANCHES)
def test_every_resolution_gives_the_same_amplitude_for_a_tone(branch):
    window, _ = an.sizes(branch, RATE)
    hz = 20 * RATE / window
    _, frames = an.measure(sine(hz, 0.25)[:, None], RATE, [branch])
    assert an.tone(frames[branch], hz) == pytest.approx(0.25, rel=1e-6)


def test_offset_and_the_highest_frequency_are_not_counted_twice():
    _, frames = an.measure(np.full((RATE, 1), 0.5), RATE, ["general"])
    assert an.tone(frames["general"], 0) == pytest.approx(0.5, rel=1e-6) and frames["general"].total[5, 0] == pytest.approx(0.25, rel=1e-6)
    top = 0.5 * (-1.0) ** np.arange(RATE)
    facts, frames = an.measure(top[:, None], RATE, ["general"])
    assert an.tone(frames["general"], RATE / 2) == pytest.approx(0.5, rel=1e-6) and facts["channels"][0]["rms_dbfs"] == pytest.approx(-6.0206, abs=1e-3)


def test_white_noise_is_flat_and_its_bands_add_up():
    noise = np.random.RandomState(1).normal(0, 0.1, (RATE * 10, 1))
    facts, frames = an.measure(noise, RATE)
    for f in frames.values():
        assert f.density[0, 2:-2].mean() == pytest.approx(0.01 / (RATE / 2), rel=0.01)
    levels = an.band_levels(frames["general"])
    for name, (low, high) in zip(an.NAMES, an.BANDS):
        assert levels[name]["share"] == pytest.approx((high - low) / (20000 - 20), rel=0.1), name
    assert sum(v["share"] for v in levels.values()) == pytest.approx(1)
    assert 11000 < np.nanmean(frames["general"].centroid) < 13000


def test_a_tone_lands_in_its_own_band():
    for name, (low, high) in zip(an.NAMES, an.BANDS):
        _, frames = an.measure(sine((low * high) ** 0.5, 0.5, 2)[:, None], RATE, ["detailed"])
        levels = an.band_levels(frames["detailed"])
        assert levels[name]["share"] > 0.98 and levels[name]["level_db"] == pytest.approx(-9.03, abs=0.1), name


def test_a_direct_sum_agrees():
    """A second way to the same numbers: the transform written out, without the fast one."""
    x = np.random.RandomState(4).normal(0, 0.2, 700)
    _, frames = an.measure(x[:, None], RATE, ["fast"])
    window = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(512) / 512)
    for row, begin in enumerate((0, 128)):
        part = x[begin:begin + 512] * window
        density = np.array([abs(sum(part * np.exp(-2j * np.pi * k * np.arange(512) / 512))) ** 2 * (1 if k in (0, 256) else 2) for k in range(257)]) / (RATE * (window**2).sum())
        assert frames["fast"].total[row, 0] == pytest.approx(density.sum() * RATE / 512, rel=1e-9)
        assert frames["fast"].centroid[row] == pytest.approx((density * np.arange(257) * RATE / 512).sum() / density.sum(), rel=1e-9)


@pytest.mark.parametrize("sizes", [(1, 7, 500), (4096,), (100000,), (333, 60000)])
def test_whole_files_and_pieces_agree(sizes):
    rs = np.random.RandomState(2)
    x = rs.normal(0, 0.3, (70001, 2)) * np.linspace(0, 1, 70001)[:, None]
    x[30000:36000] = 0
    whole, frames = an.measure(x, RATE)
    analyzer, at = an.Analyzer(RATE, 2), 0
    while at < len(x):
        size = sizes[rs.randint(len(sizes))]
        size = size if at < 3000 or size > 100 else 20000
        analyzer.feed(x[at:at + size])
        at += size
    facts, others = analyzer.finish()
    assert facts["silences"] == whole["silences"] and facts["samples"] == whole["samples"] and facts["heard_from"] == whole["heard_from"]
    for a, b in zip(facts["channels"], whole["channels"]):
        assert a["peak_at"] == b["peak_at"] and a["over_full_scale"] == b["over_full_scale"] and a["rms_dbfs"] == pytest.approx(b["rms_dbfs"], abs=1e-9)
    for name, f in frames.items():
        assert np.array_equal(f.start, others[name].start) and np.array_equal(f.valid, others[name].valid)
        for part in ("power", "cross", "flux", "density"):
            assert np.allclose(getattr(f, part), getattr(others[name], part), rtol=1e-9, atol=1e-15), (name, part)


def test_left_and_right_alike_and_opposite():
    x = np.random.RandomState(3).normal(0, 0.1, RATE)
    for right, side, correlation in ((x, 0, 1), (-x, 1, -1), (np.random.RandomState(9).normal(0, 0.1, RATE), 0.5, 0)):
        _, frames = an.measure(two(x, right), RATE, ["general"])
        found = an.band_levels(frames["general"])["presence"]
        assert found["side"] == pytest.approx(side, abs=0.05) and found["correlation"] == pytest.approx(correlation, abs=0.1)
        assert found["level_db"] == pytest.approx(10 * np.log10(0.01 * 3500 / 24000), abs=0.3)  # opposite sides do not cancel


def test_one_silent_side_or_a_mono_file_has_no_correlation():
    x = sine(500)
    _, frames = an.measure(two(x, 0 * x), RATE, ["general"])
    assert an.band_levels(frames["general"])["mid"]["correlation"] is None
    _, frames = an.measure(x[:, None], RATE, ["general"])
    found = an.band_levels(frames["general"])["mid"]
    assert found["status"] == an.VALID and found["side"] is None and found["correlation"] is None


def test_silence_gives_no_numbers_that_look_real():
    facts, frames = an.measure(np.zeros((RATE, 2)), RATE)
    assert facts["digital_silence"] and facts["silences"] == [(0, RATE)] and facts["heard_from"] is None
    assert facts["channels"][0] == {"status": an.WEAK, "peak_dbfs": None, "peak_at": None, "rms_dbfs": None, "crest_db": None, "dc": 0.0, "over_full_scale": 0, "invalid_samples": 0}
    assert all(b["status"] == an.WEAK and b["level_db"] is None for b in an.band_levels(frames["general"]).values()) and np.isnan(frames["fast"].centroid).all()


def test_rests_are_found_to_the_sample():
    x = np.full((RATE, 1), 0.5)
    x[1000:9000] = 0.0001
    x[20000:21000] = 0  # too short to be called a rest
    x[40000:] = 0
    facts, _ = an.measure(x, RATE, ["fast"])
    assert facts["silences"] == [(1000, 9000), (40000, RATE)] and (facts["heard_from"], facts["heard_to"]) == (0, 40000) and not facts["digital_silence"]


def test_overload_and_invalid_samples_are_reported_and_spoil_nothing():
    x = two(sine(100, 0.5))
    x[5000, 1], x[7000, 0], x[7001, 0] = 1.5, np.nan, np.inf
    facts, frames = an.measure(x, RATE, ["general"])
    left, right = facts["channels"]
    assert facts["first_overload_at"] == 5000 and (right["over_full_scale"], right["peak_at"]) == (1, 5000) and right["peak_dbfs"] == pytest.approx(3.52, abs=0.01)
    assert left["invalid_samples"] == 2 and left["over_full_scale"] == 0 and np.isfinite(frames["general"].power).all()


def test_an_impulse_is_seen_at_its_own_time_and_everywhere_in_frequency():
    x = np.zeros((RATE, 1))
    x[24000] = 1
    _, frames = an.measure(x, RATE, ["fast"])
    f = frames["fast"]
    found = np.flatnonzero(f.total[:, 0] > 1e-12)
    assert f.start[found[0]] > 24000 - 512 and f.start[found[-1]] < 24000 and abs(f.middle[f.total[:, 0].argmax()] - 0.5) < 128 / RATE
    row = f.power[f.total[:, 0].argmax(), 0]
    assert np.allclose(row / [b - a for a, b in an.BANDS], row[-1] / 14000, rtol=1e-6)


def test_the_end_is_kept_but_marked_and_a_short_sound_has_no_whole_window():
    _, frames = an.measure(sine(1000, seconds=0.1)[:, None], RATE)
    assert not frames["detailed"].full.any() and frames["fast"].full.sum() == (4800 - 512) // 128 + 1
    assert frames["detailed"].valid[0] == 4800 and an.band_levels(frames["detailed"])["mid"]["windows"] == 0
    last = frames["fast"]
    assert last.start[-1] + last.valid[-1] == 4800 and last.valid[-1] < 512


def test_a_louder_copy_has_the_same_shape_and_a_new_tone_is_a_change():
    x = sine(300, 0.1, 0.5)
    _, one = an.measure(np.concatenate([x, 3 * x])[:, None], RATE, ["fast"])
    _, other = an.measure(np.concatenate([x, sine(5000, 0.1, 0.5)])[:, None], RATE, ["fast"])
    near = np.abs(one["fast"].middle - 0.5) > 0.02
    assert one["fast"].flux[near][1:-4].max() < 0.02 and other["fast"].flux.max() > 0.2


def test_a_range_counts_only_the_windows_inside_it():
    _, frames = an.measure(np.concatenate([sine(100, 0.5), sine(8000, 0.5)])[:, None], RATE, ["general"])
    first, second = an.band_levels(frames["general"], 0, RATE), an.band_levels(frames["general"], RATE, 2 * RATE)
    assert first["bass"]["share"] > 0.99 and second["air"]["share"] > 0.99 and first["air"]["share"] is None or first["air"]["share"] < 1e-3


@pytest.mark.parametrize("rate,channels", [(22050, 2), (48000, 3)])
def test_what_was_never_checked_is_refused(rate, channels):
    with pytest.raises(ValueError):
        an.Analyzer(rate, channels)
