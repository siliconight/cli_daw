"""Tests with the real Airwindows Consolidated. CI skips them."""

import os
from pathlib import Path

import numpy as np
import pytest
from conftest import note, read_wav

from cli_daw.airwindows import EFFECTS

FOUND = sorted(Path(os.environ.get("CLI_DAW_STUDIO", "missing")).glob("airwindows-*/files/*.vst3"))
pytestmark = pytest.mark.skipif(not FOUND, reason="Airwindows Consolidated is not installed")


def test_every_listed_effect_loads_by_name(daw, approve, midi_file, tmp_path):
    """The plugin ignores names it does not know, so check that each one changes the sound."""
    approve("DawFixtureSynth")
    code, out = daw("plugins", "approve", FOUND[-1])
    assert code == 0 and out["result"]["confined"]
    song = tmp_path / "song"
    daw("init", song, "--bars", 1)
    daw("bus", "set", song, "master", "--gain", -30)
    notes = midi_file(note(0, 1920))
    moved = {"Baxandall2": "bass=0.75", "Parametric": "high=0.8", "ADClip8": "boost=0.5"}  # flat by default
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
