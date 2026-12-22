"""Tests with the real u-he synths. They need $CLI_DAW_UHE, the folder the synths keep
their data in, so CI skips them."""

import os
from pathlib import Path

import numpy as np
import pytest
from conftest import read_wav

from cli_daw.uhe import SYNTHS

ROOT = Path(__file__).parent.parent.parent
DATA = Path(os.environ.get("CLI_DAW_UHE", "missing"))
VST3 = Path(os.environ.get("COMMONPROGRAMFILES", "missing")) / "VST3"


@pytest.mark.parametrize("synth", SYNTHS)
def test_presets_load_and_sound_different(daw, tmp_path, synth):
    plugin = next((p for p in (VST3 / f"{synth}(x64).vst3", VST3 / f"{synth}.vst3") if p.exists()), None)
    presets = sorted(DATA.glob(f"*/{synth}.data/Presets/{synth}/*/*.h2p"))
    if not plugin or not presets:
        pytest.skip(f"{synth} is not installed")
    code, out = daw("plugins", "approve", plugin)
    assert code == 0 and out["result"]["confined"]
    audio = []
    for i, preset in enumerate([presets[0], presets[len(presets) // 2]]):
        code, out = daw("render-test", "--plugin", synth, "--midi", ROOT / "examples/chords.mid", "--seconds", 2,
                        "--patch", preset, "--out", tmp_path / f"{i}.wav")
        assert code == 0 and not out["result"]["silent"], out
        audio.append(read_wav(tmp_path / f"{i}.wav"))
    assert np.abs(audio[0] - audio[1]).max() > 0.01
