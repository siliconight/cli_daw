"""Tests with the real Surge XT. They run only where 'daw bootstrap' has installed it in
$CLI_DAW_STUDIO, so CI skips them.

Surge starts its oscillators at random phases, so two renders never match sample for
sample. These tests compare loudness in 25 frequency bands instead.
"""

import importlib.util
import os
from pathlib import Path

import numpy as np
import pytest
from conftest import note, read_wav

ROOT = Path(__file__).parent.parent.parent
SURGE = Path(os.environ.get("CLI_DAW_STUDIO", "")) / "surge-xt-1.3.4" / "Surge Synth Team"
PATCHES = SURGE / "SurgeXTData" / "patches_factory"
PAD, BRIGHT, BASS = "Pads/MKS-70 Warm Pad.fxp", "Pads/Sparkly.fxp", "Basses/Sub 1.fxp"
FX_TYPE, REVERB = 887087884, 1 / 30

pytestmark = pytest.mark.skipif(not (SURGE / "Surge XT.vst3").exists(), reason="Surge XT is not installed")


def bands(path):
    audio = read_wav(path).mean(1)
    power = np.abs(np.fft.rfft(audio * np.hanning(len(audio)))) ** 2
    hz = np.fft.rfftfreq(len(audio), 1 / 48000)
    edges = np.geomspace(50, 16000, 26)
    return 10 * np.log10([power[(hz >= a) & (hz < b)].sum() + 1e-9 for a, b in zip(edges, edges[1:])])


def difference(a, b):
    """Average difference in dB across the bands."""
    return float(np.abs(bands(a) - bands(b)).mean())


@pytest.fixture
def surge(daw, tmp_path):
    code, out = daw("plugins", "approve", SURGE / "Surge XT.vst3")
    assert code == 0 and out["result"]["confined"]

    def render(name, *options):
        code, out = daw("render-test", "--plugin", "Surge XT", "--midi", ROOT / "examples/chords.mid",
                        "--out", tmp_path / name, *options)
        assert code == 0, out
        assert not out["result"]["silent"] and out["result"]["frames"] == 480_000
        return tmp_path / name
    return render


def test_patches_load_sound_different_and_survive_reload(surge, tmp_path):
    first = {p: surge(f"{i}.wav", "--patch", PATCHES / p, "--save-state", tmp_path / f"{i}.vstpreset")
             for i, p in enumerate([PAD, BRIGHT, BASS])}
    again = {p: surge(f"{i}-reloaded.wav", "--state", tmp_path / f"{i}.vstpreset")
             for i, p in enumerate(first)}
    for a in first:
        assert difference(first[a], again[a]) < 3
        for b in first:
            if a != b:
                assert difference(first[a], again[b]) > 10


def test_reverb_adds_a_tail(daw, approve, midi_file, tmp_path):
    """The test synth stops dead at note-off, so any sound after that is the reverb."""
    approve("DawFixtureSynth")
    daw("plugins", "approve", SURGE / "Surge XT Effects.vst3")
    base = ("render-test", "--plugin", "DawFixtureSynth", "--midi", midi_file(note(0, 960)), "--seconds", 2)
    daw(*base, "--out", tmp_path / "dry.wav")
    code, out = daw(*base, "--effect", "Surge XT Effects", "--effect-param", f"{FX_TYPE}={REVERB}",
                    "--out", tmp_path / "wet.wav")
    assert code == 0 and "Reverb" in out["result"]["settings"][0]["display"]
    after = slice(26_000, 48_000)
    assert abs(read_wav(tmp_path / "dry.wav")[after]).max() == 0
    assert np.sqrt((read_wav(tmp_path / "wet.wav")[after] ** 2).mean()) > 0.001


def test_damaged_patch_is_refused(daw, surge, tmp_path):
    data = (PATCHES / PAD).read_bytes()
    for i, bad in enumerate([b"", data[:50], data[:-1], b"X" + data[1:]]):
        (tmp_path / f"{i}.fxp").write_bytes(bad)
        code, out = daw("render-test", "--plugin", "Surge XT", "--midi", ROOT / "examples/chords.mid",
                        "--patch", tmp_path / f"{i}.fxp", "--out", tmp_path / "x.wav")
        assert (code, out["error"]["code"]) == (3, "patch_invalid")


def test_reverb_can_run_fully_wet(daw, approve, midi_file, tmp_path):
    """Choosing a reverb type resets its mix, so the settings must be applied in order."""
    approve("DawFixtureSynth")
    daw("plugins", "approve", SURGE / "Surge XT Effects.vst3")
    code, out = daw("render-test", "--plugin", "DawFixtureSynth", "--midi", midi_file(note(0, 960)), "--seconds", 1,
                    "--effect", "Surge XT Effects", "--effect-param", f"{FX_TYPE}={11 / 30}",
                    "--effect-param", "720135347=1", "--out", tmp_path / "wet.wav")
    assert code == 0 and [s["display"] for s in out["result"]["settings"]] == ["Reverb 2", "100.00 %"]
    assert np.abs(read_wav(tmp_path / "wet.wav")[:240]).max() < 0.01


def test_midnight_is_exactly_three_minutes(daw, tmp_path):
    """The Phase 2 gate: 48 bars at 64 BPM, several instruments and one shared reverb."""
    for name in ("Surge XT.vst3", "Surge XT Effects.vst3"):
        daw("plugins", "approve", SURGE / name)
    spec = importlib.util.spec_from_file_location("midnight", ROOT / "examples/midnight.py")
    midnight = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(midnight)
    project = midnight.build(tmp_path / "midnight", SURGE)
    code, out = daw("bounce", project.root, "--stems", "--midi")
    result = out["result"]
    assert code == 0 and result["frames"] == 8_640_000 and result["warnings"] == []
    assert result["stem_residual_dbfs"] <= -90
    assert len(project.song["tracks"]) == 7 and sum(bool(t["sends"]) for t in project.song["tracks"]) >= 3
    assert result["files"][0]["peak_dbfs"] < -1


def test_a_note_right_at_the_start_does_not_burst(surge, midi_file, daw, tmp_path):
    """Two of three loads used to give a burst of up to +8 dB, 4 ms into the first note."""
    song = midi_file(note(0, 480, pitch=57, velocity=70))
    for i in range(6):
        _, out = daw("render-test", "--plugin", "Surge XT", "--patch", PATCHES / "Keys/EP 2.fxp", "--midi", song,
                     "--out", tmp_path / f"{i}.wav", "--seconds", 0.5)
        assert out["result"]["peak_dbfs"] < -12
