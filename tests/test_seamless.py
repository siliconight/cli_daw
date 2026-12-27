"""Exporting a song as a loop: the end is heard ringing into the start, and nothing jumps at the seam."""

import wave
from pathlib import Path

import numpy as np
import pytest
from conftest import read_wav

from cli_daw import bounce, edit
from cli_daw.errors import DawError
from cli_daw.project import Project
from cli_daw.wavefile import decode, loops

RATE = 48000


@pytest.fixture
def looped(daw, tmp_path):
    def run(audio, bar=1, bars=2, **options):
        with wave.open(str(tmp_path / "in.wav"), "wb") as f:
            f.setnchannels(2)
            f.setsampwidth(2)
            f.setframerate(RATE)
            f.writeframes((np.stack([audio, audio], 1) * 32767).astype("<i2").tobytes())
        song = edit.new_song("loop", bpm=120, bars=bars)
        song["tracks"].append({"id": "tone", "name": "tone", "type": "audio", "output": "master", "clips": []})
        root = Project.create(tmp_path / "p", song).root
        assert daw("clip", root, "tone", tmp_path / "in.wav", "--bar", bar, "--origin", "user-authored")[0] == 0
        assert daw("set", root, "--loop")[0] == 0
        code, out = daw("bounce", root, *options.get("flags", ()))
        assert code == 0, out
        return out["result"]
    return run


def test_a_note_that_rings_past_the_end_is_heard_at_the_start(looped):
    t = np.arange(3 * RATE) / RATE
    ring = 0.5 * np.sin(2 * np.pi * 220 * t) * np.exp(-t)  # starts at bar 2, two seconds before the end
    result = looped(ring, bar=2)
    heard = read_wav(Path(result["folder"]) / "master.wav")[:, 0]
    assert len(heard) == 4 * RATE and not result["warnings"]
    expected = np.zeros(4 * RATE)
    expected[2 * RATE:] = ring[:2 * RATE]
    expected[:RATE] += ring[2 * RATE:]
    body = slice(0, 4 * RATE - RATE // 20)
    assert np.abs(heard - expected)[body].max() < 1e-3


def test_nothing_jumps_at_the_seam(looped):
    t = np.arange(3 * RATE) / RATE
    tone = 0.5 * np.sin(2 * np.pi * 101.3 * t) * np.minimum(1, (3 - t) * 2)  # sounds through the seam at any phase
    result = looped(tone, bar=2, flags=("--stems", "--mix"))
    folder = Path(result["folder"])
    heard = read_wav(folder / "master.wav")[:, 0]
    twice = np.concatenate([heard, heard])
    steps = np.abs(np.diff(twice))
    assert steps[len(heard) - 5:len(heard) + 5].max() < 1.5 * steps[:len(heard) // 2].max()
    assert result["stem_residual_dbfs"] is None or result["stem_residual_dbfs"] < -90


@pytest.mark.parametrize("kind", ["float32", "pcm24"])
def test_the_end_is_blended_into_what_comes_before_the_start(tmp_path, kind):
    # A synth never repeats exactly, so the end and the lead-in differ. Here they are plain levels.
    lead, frames = 1440, 9600
    x = np.repeat(np.concatenate([np.full(lead, 0.25), np.linspace(0.25, -0.5, frames)])[:, None], 2, 1)
    path = tmp_path / "x.wav"
    if kind == "float32":
        body = x.astype("<f4").tobytes()
        head = b"RIFF" + (50 + len(body)).to_bytes(4, "little") + b"WAVEfmt " + (18).to_bytes(4, "little") + bytes.fromhex("0300020080bb000000dc05000800200000 00") \
            + b"fact" + (4).to_bytes(4, "little") + len(x).to_bytes(4, "little") + b"data" + len(body).to_bytes(4, "little")
    else:
        body = np.rint(x * 2**23).astype("<i4").reshape(-1).view(np.uint8).reshape(-1, 4)[:, :3].tobytes()
        head = b"RIFF" + (36 + len(body)).to_bytes(4, "little") + b"WAVEfmt " + (16).to_bytes(4, "little") + bytes.fromhex("0100020080bb000000650400 06001800") \
            + b"data" + len(body).to_bytes(4, "little")
    path.write_bytes(head + body)
    bounce._close_loop(path, lead, kind)
    bounce.verify_wav(path, frames, RATE, kind)
    heard = decode(path.read_bytes()).samples[:, 0]
    assert abs(heard[-1] - heard[0]) < 1e-3 and np.abs(np.diff(heard)).max() < 2e-3
    assert np.abs(heard[:frames - lead] - x[lead:frames, 0]).max() < 1e-6


def test_synths_and_automation_carry_on_across_the_seam(song, project):
    # The last note is still held by the fader's position when the first bar begins again.
    content = song({"a": [(0, 7680, 60, 100)]}, bars=2)
    content["tail"] = {"policy": "loop"}
    content["tracks"][0]["gain_automation"] = [{"tick": 0, "value": 0.0}, {"tick": 3840, "value": -12.0}, {"tick": 7680, "value": 0.0}]
    master = Path(bounce.run(project(content))["folder"]) / "master.wav"
    assert loops(master.read_bytes())  # a game engine reads there that it repeats
    heard = read_wav(master)
    level = [np.sqrt((heard[int(a * RATE):int((a + 0.1) * RATE)] ** 2).mean()) for a in (0.1, 1.95, 3.8)]
    assert len(heard) == 4 * RATE and level[0] > 2.5 * level[1] and abs(level[0] / level[2] - 1) < 0.15


def test_automation_is_read_correctly_from_the_middle():
    points = [{"tick": 0, "value": 0.0}, {"tick": 800, "value": -8.0}, {"tick": 1000, "value": 2.0}]
    made = bounce._again(points, 400, 600)
    assert made[0] == {"tick": 0, "value": -4.0} and {"tick": 400, "value": -8.0} in made
    assert [p["tick"] for p in made] == sorted({p["tick"] for p in made})
    assert made[-3:] == [{"tick": 600, "value": 0.0}, {"tick": 1400, "value": -8.0}, {"tick": 1600, "value": 2.0}]
    assert bounce._again([], 400, 600) == []
    steps = bounce._again([{"tick": 0, "value": -3.0, "step": True}, {"tick": 800, "value": 1.0, "step": True}], 400, 600)
    assert steps[0] == {"tick": 0, "value": -3.0, "step": True} and steps[1] == {"tick": 400, "value": 1.0, "step": True}


def test_a_loop_needs_one_tempo(song, project):
    content = song({"a": [(0, 960, 60, 100)]})
    content["tempo_map"].append({"tick": 3840, "bpm": 90})
    content["tail"] = {"policy": "loop"}
    with pytest.raises(DawError) as e:
        bounce.run(project(content))
    assert e.value.code == "invalid_loop"
