import json
from pathlib import Path

import jsonschema
import mido
import numpy as np
import pytest
from conftest import note, read_wav

from cli_daw import engine

SYNTH, GAIN, LATENCY = "DawFixtureSynth", "DawFixtureGain", "DawFixtureLatency"


def edges(audio):
    """First sample of each sound, and first sample of each silence after one."""
    on = np.concatenate([[False], audio[:, 0] != 0, [False]])
    changes = np.flatnonzero(on[1:] != on[:-1])
    return changes[::2].tolist(), changes[1::2].tolist()


def test_ten_seconds_is_exact(daw, approve, midi_file, tmp_path):
    approve(SYNTH)
    code, out = daw("render-test", "--plugin", SYNTH, "--midi", midi_file(note(0, 960)),
                    "--out", tmp_path / "a.wav")
    assert code == 0, out
    audio = read_wav(tmp_path / "a.wav")
    assert audio.shape == (480_000, 2)
    assert (tmp_path / "a.wav").stat().st_size == 44 + 480_000 * 6
    manifest = json.loads((tmp_path / "a.wav.json").read_text(encoding="utf-8"))
    assert manifest["plugins"][0]["name"] == SYNTH and len(manifest["plugins"][0]["fingerprint"]) == 64
    assert str(tmp_path) not in json.dumps(manifest)  # no private paths


@pytest.mark.parametrize("block", [64, 480, 512, 1023])
def test_notes_start_and_stop_on_exact_samples(daw, approve, midi_file, tmp_path, block):
    approve(SYNTH)
    song = midi_file(note(0, 240) + note(961, 333) + note(3840, 480), bpm=64)
    code, _ = daw("render-test", "--plugin", SYNTH, "--midi", song, "--out", tmp_path / "a.wav",
                  "--block-size", block, "--seconds", 6)
    assert code == 0
    def at(tick):
        return (tick * 937500 * 48000 + 480_000_000) // 960_000_000
    starts, ends = edges(read_wav(tmp_path / "a.wav"))
    assert starts == [at(0), at(961), at(3840)]
    assert ends == [at(240), at(1294), at(4320)]


def test_velocity_and_pitch(daw, approve, midi_file, tmp_path):
    approve(SYNTH)
    song = midi_file(note(0, 960, 69, 127) + note(960, 960, 81, 64))
    daw("render-test", "--plugin", SYNTH, "--midi", song, "--out", tmp_path / "a.wav", "--seconds", 1)
    audio = read_wav(tmp_path / "a.wav")[:, 0]
    loud, quiet = audio[:24000], audio[24000:]
    assert abs(loud).max() == pytest.approx(0.25, abs=1e-6)
    assert abs(quiet).max() == pytest.approx(0.25 * 64 / 127, abs=1e-6)
    for part, hz in ((loud, 440), (quiet, 880)):
        assert np.count_nonzero(np.diff(np.sign(part)) > 0) * 2 == pytest.approx(hz, abs=3)


def test_same_input_gives_identical_audio(daw, approve, midi_file, tmp_path):
    approve(SYNTH)
    song = midi_file(note(0, 960))
    for name in ("a.wav", "b.wav"):
        daw("render-test", "--plugin", SYNTH, "--midi", song, "--out", tmp_path / name, "--seconds", 1)
    assert (tmp_path / "a.wav").read_bytes() == (tmp_path / "b.wav").read_bytes()


def test_effect_changes_the_sound_by_the_expected_amount(daw, approve, midi_file, tmp_path):
    approve(SYNTH, GAIN)
    base = ("render-test", "--plugin", SYNTH, "--midi", midi_file(note(0, 960)), "--seconds", 1,
            "--format", "float32")
    daw(*base, "--out", tmp_path / "dry.wav")
    code, _ = daw(*base, "--effect", GAIN, "--effect-param", "1=0.25", "--out", tmp_path / "wet.wav")
    assert code == 0
    assert np.allclose(read_wav(tmp_path / "wet.wav"), read_wav(tmp_path / "dry.wav") / 2, atol=1e-7)


def test_effect_latency_is_compensated(daw, approve, midi_file, tmp_path):
    approve(SYNTH, LATENCY)
    base = ("render-test", "--plugin", SYNTH, "--midi", midi_file(note(480, 960)), "--seconds", 1)
    daw(*base, "--out", tmp_path / "dry.wav")
    _, out = daw(*base, "--effect", LATENCY, "--effect", LATENCY, "--out", tmp_path / "wet.wav")
    assert out["result"]["latency_samples"] == 128
    assert np.array_equal(read_wav(tmp_path / "wet.wav"), read_wav(tmp_path / "dry.wav"))


def test_settings_survive_save_and_reload(daw, approve, midi_file, tmp_path):
    approve(SYNTH)
    base = ("render-test", "--plugin", SYNTH, "--midi", midi_file(note(0, 960)), "--seconds", 1)
    daw(*base, "--param", "1=0.3", "--save-state", tmp_path / "s.vstpreset", "--out", tmp_path / "a.wav")
    code, _ = daw(*base, "--state", tmp_path / "s.vstpreset", "--out", tmp_path / "b.wav")
    assert code == 0
    daw(*base, "--out", tmp_path / "default.wav")
    assert (tmp_path / "a.wav").read_bytes() == (tmp_path / "b.wav").read_bytes()
    assert (tmp_path / "a.wav").read_bytes() != (tmp_path / "default.wav").read_bytes()


@pytest.mark.parametrize("content", [b"", b"garbage" * 50, b"VST3" + b"\xff" * 200])
def test_damaged_settings_are_rejected(daw, approve, midi_file, tmp_path, content):
    approve(SYNTH)
    (tmp_path / "bad.vstpreset").write_bytes(content)
    code, out = daw("render-test", "--plugin", SYNTH, "--midi", midi_file(note(0, 960)),
                    "--state", tmp_path / "bad.vstpreset", "--out", tmp_path / "a.wav")
    assert (code, out["error"]["code"]) == (5, "state_failed")
    assert not (tmp_path / "a.wav").exists()


def test_controllers_are_mapped_or_reported(daw, approve, midi_file, tmp_path):
    approve(SYNTH)
    song = midi_file(note(0, 1920) + [
        (960, mido.Message("control_change", control=7, value=0)),
        (960, mido.Message("control_change", control=20, value=5))])
    _, out = daw("render-test", "--plugin", SYNTH, "--midi", song, "--out", tmp_path / "a.wav",
                 "--seconds", 1)
    assert edges(read_wav(tmp_path / "a.wav")) == ([0], [24000])
    assert out["result"]["unmapped_controllers"] == [20]
    assert any("20" in w for w in out["result"]["warnings"])


@pytest.mark.parametrize("plugin, error", [
    ("DawFixtureBadAudio", "invalid_audio"), ("DawFixtureCrashOnRender", "plugin_crashed")])
def test_failed_render_leaves_nothing_behind(daw, approve, midi_file, tmp_path, plugin, error):
    approve(plugin)
    song = midi_file(note(0, 960))
    folder = tmp_path / "out"
    folder.mkdir()
    code, out = daw("render-test", "--plugin", plugin, "--midi", song, "--out", folder / "a.wav")
    assert (code, out["error"]["code"]) == (5, error)
    assert list(folder.iterdir()) == []


@pytest.mark.parametrize("existing", ["a.wav", "a.wav.json"])
def test_existing_files_are_never_replaced(daw, approve, midi_file, tmp_path, existing):
    approve(SYNTH)
    (tmp_path / existing).write_text("mine")
    code, out = daw("render-test", "--plugin", SYNTH, "--midi", midi_file(note(0, 960)),
                    "--out", tmp_path / "a.wav")
    assert (code, out["error"]["code"]) == (6, "output_exists")
    assert (tmp_path / existing).read_text() == "mine"


def test_effect_is_not_accepted_as_instrument(daw, approve, midi_file, tmp_path):
    approve(GAIN)
    code, out = daw("render-test", "--plugin", GAIN, "--midi", midi_file(note(0, 960)),
                    "--out", tmp_path / "a.wav")
    assert (code, out["error"]["code"]) == (5, "unsupported_buses")


def test_unknown_parameter(daw, approve, midi_file, tmp_path):
    approve(SYNTH)
    code, out = daw("render-test", "--plugin", SYNTH, "--midi", midi_file(note(0, 960)),
                    "--param", "999=0.5", "--out", tmp_path / "a.wav")
    assert (code, out["error"]["code"]) == (5, "invalid_parameter")


def test_requests_match_the_published_schema(daw, approve, midi_file, tmp_path, monkeypatch):
    schema = json.loads((Path(__file__).parent.parent / "schemas/engine-request.schema.json").read_text())
    jsonschema.Draft202012Validator.check_schema(schema)
    seen, real = [], engine.call

    def spy(command, params, timeout=30, **options):
        jsonschema.validate({"protocol": 1, "command": command, "params": params}, schema)
        seen.append(command)
        return real(command, params, timeout, **options)

    monkeypatch.setattr(engine, "call", spy)
    approve(SYNTH, GAIN)
    code, _ = daw("render-test", "--plugin", SYNTH, "--effect", GAIN, "--param", "1=0.5",
                  "--midi", midi_file(note(0, 960)), "--out", tmp_path / "a.wav", "--seconds", 1,
                  "--save-state", tmp_path / "s.vstpreset")
    assert code == 0 and seen == ["describe", "describe", "render"]
