"""Meters against the test signals that EBU Tech 3341 and 3342 describe, tempo, exact loops, and finding reused audio."""

import numpy as np
import pytest

from cli_daw import measure, meter, reuse
from cli_daw.errors import DawError
from cli_daw.fx import make
from cli_daw.wavefile import decode, encode

RATE = 48000


def tones(*steps, hz=1000.0, rate=RATE):
    """1 kHz on both sides at some dBFS, for some seconds each."""
    level = np.concatenate([np.full(round(s * rate), 10 ** (db / 20)) for db, s in steps])
    return np.repeat((level * np.sin(2 * np.pi * hz * np.arange(len(level)) / rate))[:, None], 2, 1)


@pytest.mark.parametrize("rate", [44100, 48000, 96000])
def test_loudness_of_a_plain_tone_at_any_rate(rate):
    assert abs(meter.loudness(tones((-23, 20), rate=rate), rate) + 23) <= 0.1


@pytest.mark.parametrize("steps,expected", [
    ([(-33, 20)], -33), ([(-36, 10), (-23, 60), (-36, 10)], -23), ([(-72, 10), (-36, 10), (-23, 60), (-36, 10), (-72, 10)], -23),
    ([(-26, 20), (-20, 20.1), (-26, 20)], -23)])
def test_average_loudness_ignores_quiet_passages_as_the_standard_says(steps, expected):
    assert abs(meter.loudness(tones(*steps)) - expected) <= 0.1


def test_short_and_momentary_loudness():
    pulses = tones(*[(-20, 1.34), (-30, 1.66)] * 5)
    settled = meter.short_term(pulses)
    assert np.abs(settled + 23).max() <= 0.1
    quick = tones(*[(-20, 0.18), (-30, 0.22)] * 25)
    assert abs(meter.momentary(quick) + 23) <= 0.1


@pytest.mark.parametrize("steps,expected", [
    ([(-20, 20), (-30, 20)], 10), ([(-20, 20), (-15, 20)], 5), ([(-40, 20), (-20, 20)], 20), ([(-50, 20), (-35, 20), (-20, 20), (-35, 20), (-50, 20)], 15)])
def test_loudness_range(steps, expected):
    assert abs(meter.loudness_range(tones(*steps)) - expected) <= 1


@pytest.mark.parametrize("phase", [0, 45, 60, 67.5])
def test_true_peak_sees_what_lies_between_samples(phase):
    for part, level, expected in ((4, 0.5, -6), (6, 0.5, -6), (8, 0.5, -6), (4, 1.41, 3)):
        wave = level * np.sin(2 * np.pi * np.arange(RATE) / part + np.radians(phase))
        ramp = np.minimum(1, np.minimum(np.arange(RATE), np.arange(RATE)[::-1]) / 4800)  # a sudden start has peaks of its own
        found = meter.true_peak(np.repeat((wave * ramp)[:, None], 2, 1))
        assert expected - 0.4 <= found <= expected + 0.2


def beat(bpm, seconds=16, seed=1):
    """Kick, hat and snare with some noise."""
    rs = np.random.RandomState(seed)
    audio = rs.normal(0, 0.001, (seconds * RATE, 2))
    kinds = [make.make({"kind": "thump", "seconds": 0.25, "seed": 1}), make.make({"kind": "noise", "seconds": 0.12, "seed": 2}) * np.linspace(1, 0, 5760)[:, None] ** 3]
    step, n = 60 / bpm / 2, 0
    while (at := round((0.3 + n * step) * RATE)) + 12000 < len(audio):
        for kind, level in ((0, 0.7 if n % 8 == 0 else 0.4 if n % 8 == 5 else 0), (1, 0.5 if n % 8 == 4 else 0.12)):
            audio[at:at + len(kinds[kind])] += kinds[kind] * level
        n += 1
    return audio


@pytest.mark.parametrize("bpm", [74, 96.5, 120, 141])
def test_tempo_is_found(bpm):
    found = measure.tempo(beat(bpm), RATE)
    ratio = found["bpm"] / bpm
    assert min(abs(ratio - r) for r in (1, 2, 0.5)) < 0.005


def test_rain_has_no_tempo():
    assert measure.tempo(make.make({"kind": "drops", "seconds": 8, "density": 800}), RATE) is None


def test_a_cut_loop_is_exact_and_has_no_click(tmp_path):
    source = tmp_path / "beat.wav"
    source.write_bytes(encode(beat(96.5), RATE))
    made = measure.cut(source, tmp_path / "loop.wav", bars=2, bpm=96.5)
    data = (tmp_path / "loop.wav").read_bytes()
    loop = decode(data).samples.astype(float)
    assert made["frames"] == len(loop) == round(8 * 60 / 96.5 * RATE) and b"smpl" in data
    step = np.abs(loop[0] - loop[-1]).max()
    assert step < 0.01
    whole = np.tile(loop, (10, 1))
    assert len(whole) == 10 * len(loop) and abs(measure.tempo(whole, RATE)["bpm"] / 96.5 - 1) < 0.005
    with pytest.raises(DawError, match="already exists"):
        measure.cut(source, tmp_path / "loop.wav", bars=2)
    with pytest.raises(DawError, match="need"):
        measure.cut(source, tmp_path / "long.wav", bars=40, bpm=60)


def test_a_reused_recording_is_found_inside_a_mix_and_others_are_not():
    known = {}
    clips = {}
    for i, kind in enumerate(("whoosh", "ring", "bubbles", "drops", "tone")):
        clips[kind] = make.make({"kind": kind, "seconds": 2, "seed": 40 + i, "density": 40, "hz": 500})
        known[kind] = reuse.marks(clips[kind], RATE)
    song = beat(110, 12) * 0.6
    assert reuse.find(song, RATE, known) == []
    song[5 * RATE:7 * RATE] += clips["bubbles"] * 0.35
    found = reuse.find(song, RATE, known)
    assert [f["name"] for f in found] == ["bubbles"] and abs(found[0]["at_seconds"] - 5) < 0.1


def test_a_report_names_faults():
    wave = np.clip(tones((3, 4)), -1, 1) + 0
    r = measure.report(wave, RATE)
    assert r["clipped_runs"] and any("Clipped" in line for line in measure.words(r))
    assert any("cancel" in line for line in measure.words(measure.report(tones((-12, 4)) * [1, -1], RATE)))
    assert "silence" in measure.words(measure.report(np.zeros((RATE, 2)), RATE))[0]
