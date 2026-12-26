"""Tests with the real Airwindows Consolidated. CI skips them."""

import os
from pathlib import Path

import numpy as np
import pytest
from conftest import note, read_wav

from cli_daw.airwindows import EFFECTS
from cli_daw.production import ROLES

FOUND = sorted(Path(os.environ.get("CLI_DAW_STUDIO", "missing")).glob("airwindows-*/files/*.vst3"))
pytestmark = pytest.mark.skipif(not FOUND, reason="Airwindows Consolidated is not installed")


def test_every_listed_effect_loads_by_name(daw, approve, midi_file, tmp_path):
    """The plugin ignores names it does not know, so check that each one changes the sound."""
    approve("DawFixtureSynth")
    code, out = daw("plugins", "approve", FOUND[-1])
    assert code == 0 and out["result"]["confined"]
    song = tmp_path / "song"
    daw("init", song, "--bars", 1)
    daw("set", song, "--tail", 5)  # some of them are reverbs
    daw("bus", "set", song, "master", "--gain", -30)
    notes = midi_file(note(0, 1920))
    moved = {"Baxandall2": "bass=0.75", "Parametric": "high=0.8", "ADClip8": "boost=0.5",
             "BiquadHiLo": "highpass=1", "Wider": "center=0.2"}  # flat by default
    choices = [None, *(f"{e}:{moved[e]}" if e in moved else e for e in EFFECTS)]
    for i, effect in enumerate(choices):
        assert daw("track", "add", song, f"t{i}", "--plugin", "DawFixtureSynth")[0] == 0
        assert daw("clip", song, f"t{i}", notes, "--origin", "user-authored")[0] == 0
        if effect:
            assert daw("effect", song, f"t{i}", "--airwindows", effect)[0] == 0
    code, out = daw("bounce", song, "--stems")
    assert code == 0 and out["result"]["warnings"] == []
    stems = [read_wav(p) for p in sorted((Path(out["result"]["folder"]) / "stems").glob("*.wav"))]
    assert len(stems) == len(choices)
    for i, a in enumerate(stems):
        assert np.isfinite(a).all() and np.abs(a).max() > 0.001
        for j, b in enumerate(stems[:i]):
            assert np.abs(a - b).max() > 1e-4, (choices[i], choices[j])


def test_every_role_has_a_working_sound(daw, approve, midi_file, tmp_path):
    approve("DawFixtureSynth")
    daw("plugins", "approve", FOUND[-1])
    song, notes = tmp_path / "song", midi_file(note(0, 1920))
    daw("init", song, "--bars", 1)
    daw("bus", "set", song, "master", "--gain", -30)
    for role in ROLES:
        assert daw("track", "add", song, role, "--plugin", "DawFixtureSynth")[0] == 0
        assert daw("clip", song, role, notes, "--origin", "user-authored")[0] == 0
        assert daw("channel", song, role, "--role", role)[0] == 0
    assert daw("pump", song, "pad", "--follow", "kick")[0] == 0
    assert daw("lfo", song, "texture", "--shape", "random", "--control", "pan", "--every", 0.5)[0] == 0
    code, out = daw("bounce", song, "--stems")
    assert code == 0
    for role, stem in zip(ROLES, sorted((Path(out["result"]["folder"]) / "stems").glob("*.wav"))):
        audio = read_wav(stem)
        assert np.isfinite(audio).all() and np.abs(audio).max() > 0.001, role
        if role in ("bass", "kick"):
            assert np.abs(audio[:, 0] - audio[:, 1]).max() < 1e-3, role  # stays in the center


def test_brighter_and_deeper_do_what_they_say(daw, approve, tmp_path, midi_file):
    """Measured on noise-like material: the named band moves, the others hardly do, and wishes add up to a limit."""
    from cli_daw import measure, revise
    from cli_daw.fx import make
    from cli_daw.project import Project
    from cli_daw.wavefile import encode
    daw("plugins", "approve", FOUND[-1])
    root, file = tmp_path / "noise", tmp_path / "noise.wav"
    file.write_bytes(encode(make.make({"kind": "noise", "seconds": 4, "seed": 3}) * 0.1, 48000))
    daw("init", root, "--bars", 2)
    assert daw("track", "add", root, "pad", "--audio")[0] == 0
    code, out = daw("clip", root, "pad", file, "--origin", "user-authored")
    assert code == 0, out

    def heard():
        audio = measure.load(Path(daw("bounce", root)[1]["result"]["folder"]) / "master.wav").samples
        power = np.abs(np.fft.rfft(audio[:, 0])) ** 2
        freq = np.fft.rfftfreq(len(audio), 1 / 48000)
        return {hz: 10 * np.log10(power[(freq > hz / 1.12) & (freq < hz * 1.12)].mean()) for hz in (130, 500, 6000, 9000, 14000)}
    plain = heard()
    revise.run(Project.open(root), "brighter pad")
    bright = heard()
    assert all(2.5 < bright[hz] - plain[hz] < 5 for hz in (6000, 9000, 14000)) and all(abs(bright[hz] - plain[hz]) < 0.7 for hz in (130, 500))  # all the highs, not one spot
    revise.run(Project.open(root), "deeper pads")
    deep = heard()
    assert 2 < deep[130] - bright[130] < 5 and abs(deep[6000] - bright[6000]) < 0.7
    for _ in range(4):
        revise.run(Project.open(root), "much brighter pads")
    assert heard()[6000] - plain[6000] < 11
