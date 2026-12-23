"""Tests with the real sfizz, using samples generated here. CI skips them."""

import os
import wave
from pathlib import Path

import numpy as np
import pytest
from conftest import note, read_wav

SFIZZ = Path(os.environ.get("COMMONPROGRAMFILES", "")) / "VST3" / "sfizz.vst3"
RATE = 48000

pytestmark = pytest.mark.skipif(not SFIZZ.exists(), reason="sfizz is not installed")


def tone(path, hz, seconds=3):
    """Long enough that sfizz must stream it from disk, not only from its preload."""
    samples = np.sin(2 * np.pi * hz * np.arange(RATE * seconds) / RATE) * 0.5
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes((samples * 32767).astype("<i2").tobytes())


def instrument(folder, hz):
    (folder / "samples").mkdir(parents=True)
    tone(folder / "samples" / "tone.wav", hz)
    sfz = folder / "tone.sfz"
    sfz.write_text("<region> sample=samples/tone.wav pitch_keycenter=69 lokey=0 hikey=127 ampeg_release=0.01\n")
    return sfz


def pitch(audio):
    audio = audio.mean(1)
    return np.argmax(np.abs(np.fft.rfft(audio * np.hanning(len(audio))))) * RATE / len(audio)


@pytest.fixture
def play(daw, midi_file, tmp_path):
    code, out = daw("plugins", "approve", SFIZZ)
    assert code == 0 and out["result"]["confined"], out

    def run(name, *options, key=69):
        code, out = daw("render-test", "--plugin", "sfizz", "--midi", midi_file(note(0, 3840, key)),
                        "--seconds", 3, "--out", tmp_path / name, *options)
        assert code == 0, out
        return read_wav(tmp_path / name)
    return run


def test_sfz_loads_sounds_different_and_survives_reload(play, tmp_path):
    a, b = instrument(tmp_path / "a", 440), instrument(tmp_path / "b", 660)
    first = play("a.wav", "--sfz", a, "--save-state", tmp_path / "a.vstpreset")
    assert abs(pitch(first[:RATE]) - 440) < 2
    assert abs(pitch(play("up.wav", "--sfz", a, key=81)[:RATE // 2]) - 880) < 4
    assert abs(pitch(play("b.wav", "--sfz", b)[:RATE]) - 660) < 2
    # Still sounding after the part sfizz preloads, and silent after the note ends.
    assert np.abs(first[RATE:2 * RATE - 1000]).max() > 0.05
    assert np.abs(first[-RATE // 2:]).max() < 0.001
    again = play("again.wav", "--state", tmp_path / "a.vstpreset", "--sounds", tmp_path / "a")
    assert np.abs(again - first).max() < 0.001


def test_folder_with_spaces_and_accents(play, tmp_path):
    audio = play("x.wav", "--sfz", instrument(tmp_path / "Ma musique é 音", 440))
    assert abs(pitch(audio[:RATE]) - 440) < 2


def test_missing_sample_is_silent_not_a_substitute(play, tmp_path):
    sfz = instrument(tmp_path / "a", 440)
    (tmp_path / "a" / "samples" / "tone.wav").unlink()
    assert np.abs(play("x.wav", "--sfz", sfz)).max() == 0


def test_a_project_plays_a_recorded_instrument(daw, home, tmp_path, monkeypatch):
    """The sample folder is shared with the plugin only for the export, and exports repeat exactly."""
    from cli_daw import recorded
    assert daw("plugins", "approve", SFIZZ)[0] == 0
    instrument(tmp_path / "real" / "Lib", 440)
    monkeypatch.setattr(recorded, "pack", lambda: {"sources": [{
        "id": "Lib", "title": "Test", "license": "CC0-1.0", "files": [],
        "instruments": [{"file": "tone.sfz", "name": "Tone", "family": "Winds", "roles": ["lead"], "tags": []}]}]})
    (home / "recorded.json").write_text('{"folder": "%s"}' % (tmp_path / "real").as_posix())
    song = tmp_path / "song"

    def run(*args):
        code, out = daw(*args)
        assert code == 0, out
        return out["result"]
    run("init", song, "--bars", 2)
    run("track", "add", song, "tone", "--recorded", "Tone")
    midi = tmp_path / "in.mid"
    from mido import Message, MidiFile, MidiTrack
    file = MidiFile(ticks_per_beat=960)
    file.tracks.append(MidiTrack([Message("note_on", note=69, velocity=100, time=0), Message("note_off", note=69, time=3840)]))
    file.save(midi)
    run("clip", song, "tone", midi, "--origin", "user-authored")
    first, second = run("bounce", song), run("bounce", song)
    assert first["files"][0]["sha256"] == second["files"][0]["sha256"]
    assert abs(pitch(read_wav(Path(first["folder"]) / "master.wav")[:RATE]) - 440) < 2


def test_a_decent_sampler_preset_plays_as_its_maker_wrote_it(daw, midi_file, tmp_path):
    """Levels by velocity, taking turns and muting, heard through the real player."""
    from cli_daw.recorded import own
    assert daw("plugins", "approve", SFIZZ)[0] == 0
    for name, hz in (("a", 440), ("b", 660)):
        tone(tmp_path / f"{name}.wav", hz)

    def run(name, body, *notes):
        (tmp_path / f"{name}.sfz").write_text(own.to_sfz(f"<DecentSampler>{body}</DecentSampler>", lambda path: path)[0])
        code, out = daw("render-test", "--plugin", "sfizz", "--sfz", tmp_path / f"{name}.sfz", "--seconds", 3, "--out", tmp_path / f"{name}-out.wav",
                        "--midi", midi_file([e for n in notes for e in note(*n)]))
        assert code == 0, out
        return read_wav(tmp_path / f"{name}-out.wav")
    sample = '<sample path="{}.wav" rootNote="{}" loNote="{}" hiNote="{}"/>'
    first, second = slice(RATE // 10, RATE * 2 // 5), slice(RATE * 11 // 10, RATE * 7 // 5)  # notes are 1 second apart

    soft = run("soft", f"<groups><group>{sample.format('a', 69, 0, 127)}</group></groups>", (0, 960, 69, 127), (1920, 960, 69, 64))
    assert 20 * np.log10(soft[second].std() / soft[first].std()) == pytest.approx(-5.95, abs=0.1)
    turns = run("turns", '<groups seqMode="random">' + "".join(
        f'<group seqPosition="{i}">{sample.format(n, 69, 0, 127)}</group>' for i, n in ((1, "a"), (2, "b"))) + "</groups>",
        (0, 960), (1920, 960))
    assert [round(pitch(turns[s]) / 220) for s in (first, second)] == [2, 3]
    muted = run("muted", f'<groups><group tags="open" silencedByTags="closed">{sample.format("a", 46, 46, 46)}</group>'
                f'<group tags="closed">{sample.format("b", 42, 42, 42)}</group></groups>', (0, 5000, 46), (1920, 100, 42))
    assert muted[first].std() > 0.05 and muted[RATE * 3 // 2:RATE * 2].std() < 0.001
