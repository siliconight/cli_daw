import random

import mido
import pytest
from conftest import note

from cli_daw import midi
from cli_daw.errors import DawError


def test_reads_notes_tempo_and_controllers(midi_file):
    song = midi.load(midi_file(note(0, 960) + [
        (10, mido.Message("pitchwheel", pitch=0)), (20, mido.Message("program_change", program=3))],
        bpm=64))
    assert song["notes"] == [{"tick": 0, "duration": 960, "channel": 0, "pitch": 69, "velocity": 127}]
    assert song["tempo"] == [{"tick": 0, "micros_per_quarter": 937500}]
    assert song["controllers"][0]["number"] == 129
    assert song["ignored"] == ["program_change"]


def test_unfinished_note_is_closed(midi_file):
    song = midi.load(midi_file([(0, mido.Message("note_on", note=60, velocity=9)),
                                (500, mido.Message("control_change", control=1, value=1))]))
    assert song["notes"][0]["duration"] == 500


@pytest.mark.parametrize("data", [
    b"", b"MThd", b"RIFF" + b"\0" * 100,
    b"MThd\0\0\0\6\0\1\0\1\3\xc0MTrk\x7f\xff\xff\xff\0",  # claims 2 GB
    b"MThd\0\0\0\6\0\1\0\1\0\0MTrk\0\0\0\4\0\xff\x2f\0",  # zero ticks per beat
    b"MThd\0\0\0\6\0\2\0\1\3\xc0MTrk\0\0\0\4\0\xff\x2f\0",  # type 2
])
def test_bad_files_are_rejected(tmp_path, data):
    (tmp_path / "x.mid").write_bytes(data)
    with pytest.raises(DawError):
        midi.load(tmp_path / "x.mid")


def test_oversized_file_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(midi, "MAX_BYTES", 100)
    (tmp_path / "x.mid").write_bytes(b"MThd" + b"\0" * 200)
    with pytest.raises(DawError, match="too large"):
        midi.load(tmp_path / "x.mid")


def test_damaged_files_never_escape_as_other_errors(midi_file, tmp_path):
    good = midi_file([e for i in range(20) for e in note(i * 100, 50, 60 + i)]).read_bytes()
    rng = random.Random(1)
    target = tmp_path / "x.mid"
    for _ in range(1500):
        data = bytearray(good)
        for _ in range(rng.randint(1, 6)):
            data[rng.randrange(len(data))] = rng.randrange(256)
        target.write_bytes(data[:rng.randint(1, len(data))] if rng.random() < 0.2 else data)
        try:
            song = midi.load(target)
        except DawError:
            continue
        assert all(n["duration"] >= 0 and 1 <= n["velocity"] <= 127 for n in song["notes"])
