"""The shared reverb's predelay and low cut, and the electric piano's tremolo, measured on the real plugins."""

import copy
import os
import wave
from pathlib import Path

import numpy as np
import pytest
from conftest import read_wav

from cli_daw import edit, production
from cli_daw.project import Project

STUDIO = Path(os.environ.get("CLI_DAW_STUDIO", "") or "missing")
SURGE = STUDIO / "surge-xt-1.3.4/Surge Synth Team/Surge XT Effects.vst3"
AIR = next(iter(STUDIO.glob("airwindows-*/files/Airwindows Consolidated.vst3")), Path("missing"))
RATE = 48000

pytestmark = pytest.mark.skipif(not (SURGE.exists() and AIR.exists()), reason="The studio plugins are not installed")


def wet(daw, tmp_path, name, audio, inserts):
    """What comes out of a bus with these effects when this audio goes in."""
    with wave.open(str(tmp_path / f"{name}-in.wav"), "wb") as f:
        f.setnchannels(2)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes((np.stack([audio, audio], 1) * 32767).astype("<i2").tobytes())
    project = Project.create(tmp_path / name, edit.new_song(name, bpm=90, bars=2))
    song = copy.deepcopy(project.song)
    song["tracks"].append({"id": "in", "name": "in", "type": "audio", "output": "fx", "clips": []})
    song["buses"].insert(0, {"id": "fx", "name": "fx", "output": "master", "inserts": inserts(project)})
    project.commit(song, "Set up")
    assert daw("clip", tmp_path / name, "in", tmp_path / f"{name}-in.wav", "--origin", "user-authored")[0] == 0
    code, out = daw("bounce", tmp_path / name)
    assert code == 0, out
    return read_wav(Path(out["result"]["folder"]) / "master.wav").mean(1)


@pytest.fixture
def plugins(daw):
    for plugin in (SURGE, AIR):
        code, out = daw("plugins", "approve", plugin)
        assert code == 0, out


def rms(x):
    return 10 * np.log10((x**2).mean() + 1e-12)


def test_reverb_waits_for_the_attack_and_leaves_out_the_lows(plugins, daw, tmp_path):
    def inserts(project):
        return production.reverb(project, 90, 0.55)
    click = np.zeros(RATE * 2)
    click[RATE // 2:RATE // 2 + 200] = 0.8
    heard = wet(daw, tmp_path, "click", click, inserts)
    first = np.argmax(np.abs(heard) > np.abs(heard).max() * 0.02) / RATE - 0.5
    assert 0.065 < first < 0.09  # a 1/64 note at 90 bpm is 42 ms, and the reverb needs about 35 to build

    t = np.arange(RATE * 2) / RATE
    level = {hz: rms(wet(daw, tmp_path, f"tone{hz}", 0.3 * np.sin(2 * np.pi * hz * t), inserts)) for hz in (70, 1000)}
    without = rms(wet(daw, tmp_path, "uncut", 0.3 * np.sin(2 * np.pi * 70 * t), lambda p: inserts(p)[:1]))
    assert level[70] < without - 12 and level[1000] > level[70] + 12


def test_the_tremolo_throbs_gently(plugins, daw, tmp_path):
    t = np.arange(RATE * 4) / RATE
    heard = wet(daw, tmp_path, "throb", 0.3 * np.sin(2 * np.pi * 500 * t),
                lambda p: [{"id": "t", **edit.airwindows_spec(p, "Tremolo", production.TREMOLO)}])
    envelope = np.sqrt((heard[RATE:4 * RATE].reshape(-1, 480) ** 2).mean(1))
    speed = np.argmax(np.abs(np.fft.rfft(envelope - envelope.mean()))) / 3
    depth = 20 * np.log10(envelope.max() / envelope.min())
    assert 4.5 < speed < 6.5 and 2 < depth < 6


def test_the_sub_filter_leaves_only_the_low_notes(plugins, daw, tmp_path):
    t = np.arange(RATE * 4) / RATE
    sweep = sum(0.1 * np.sin(2 * np.pi * hz * t) for hz in (50, 200, 400, 1000))
    heard = wet(daw, tmp_path, "sub", sweep, lambda p: [{"id": "s", **edit.airwindows_spec(p, *production.cut_above(100, RATE))}])
    spectrum = 20 * np.log10(np.abs(np.fft.rfft(heard[RATE:3 * RATE] * np.hanning(2 * RATE))) + 1e-9)
    level = {hz: spectrum[2 * hz - 2:2 * hz + 3].max() for hz in (50, 200, 400, 1000)}
    reference = 20 * np.log10(0.1 * RATE / 2)
    assert abs(level[50] - reference) < 3
    assert level[200] < level[50] - 25 and level[400] < level[50] - 50 and level[1000] < level[50] - 50
