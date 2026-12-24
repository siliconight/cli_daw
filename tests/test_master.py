"""The master chain: gentle moves, only where they are needed, and a result that holds up at any volume."""

import numpy as np
import pytest

from cli_daw import airwindows, meter, production

RATE = 48000


def wave(hz, seconds=4.0, level=0.2):
    return np.repeat((level * np.sin(2 * np.pi * hz * np.arange(int(seconds * RATE)) / RATE))[:, None], 2, 1)


def test_ears_follow_the_published_curves():
    # ISO 226:2003 at 40 phon: 100 Hz needs 64.4 dB, 1 kHz 40 dB and 4 kHz 36.6 dB
    assert meter.ears(np.array([100.0, 1000.0, 4000.0]), 40) == pytest.approx([-24.4, 0, 3.4], abs=0.1)
    quiet, loud = (meter.ears(np.array([50.0]), p)[0] for p in (45, 90))
    assert loud - quiet > 15  # bass comes back when it gets loud


def test_a_mix_of_only_bass_is_lost_at_low_volume():
    balanced, boomy = wave(60) + wave(1000), wave(60) + wave(1000, level=0.002)
    assert meter.translation(balanced)["whisper_loss"] < 2 < meter.translation(boomy)["whisper_loss"]
    assert meter.translation(boomy)["loud_sub"] > -8 > meter.translation(balanced)["loud_sub"]
    assert meter.translation(wave(3000) + wave(1000, level=0.05))["loud_edge"] > 0


def test_true_peak_sees_between_the_samples():
    x = 0.5 * np.sin(2 * np.pi * RATE / 4 * np.arange(RATE) / RATE + np.pi / 4)
    audio = np.stack([x, x], 1)
    assert 20 * np.log10(np.abs(audio).max()) == pytest.approx(-9.03, abs=0.05)
    assert meter.true_peak(audio[1000:-1000]) == pytest.approx(-6.02, abs=0.3)


def test_the_master_never_moves_more_than_3_db():
    values = airwindows.settings_of(airwindows.effect_state(*production.master_tone(9, -12, 8)))
    assert [production.eq_db(values[i]) for i in (7, 4, 1)] == pytest.approx([3, -3, 3], abs=0.05)


def test_only_harsh_moments_are_turned_down():
    frame, steady = RATE // 4, wave(500) + wave(2900, level=0.02)
    assert not production.harsh_cuts(steady, frame).any()
    spiky = steady.copy()
    spiky[RATE:RATE + frame] += wave(2900, 0.25, 0.3)
    cuts = production.harsh_cuts(spiky, frame)
    assert cuts.argmax() == 4 and cuts[4] == production.MASTER_MOST and not cuts[[0, 1, 2, 6, 7, 8]].any()
    assert not production.harsh_cuts(spiky[:100], frame).any()


def test_the_final_fader_makes_room_between_the_samples():
    from cli_daw import assemble
    t = np.arange(48000)
    wave = np.sin(2 * np.pi * t / 4 + np.pi / 4)  # every sample is 3 dB below the real peak
    heard = np.stack([wave, wave], 1) * 1.2
    master = {"gain_db": -1}
    assemble._stay_below(master, heard)
    moved = 10 ** ((master["gain_db"] + 1) / 20)
    assert -1.7 < meter.true_peak(heard[1000:-1000] * moved) < -1
    quiet = {"gain_db": -1}
    assemble._stay_below(quiet, heard * 0.1)
    assert quiet == {"gain_db": -1}
