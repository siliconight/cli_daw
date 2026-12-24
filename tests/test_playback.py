from __future__ import annotations

import threading
import time

import numpy as np
import pytest

from cli_daw import bounce, engine, playback
from cli_daw.errors import DawError
from cli_daw.wavefile import encode

RATE = 48000
NOTES = {"a": [(0, 960, 69, 100), (1920, 1920, 72, 90)]}


@pytest.fixture
def heard(monkeypatch, tmp_path):
    """Plays to a device that makes no sound but keeps real time, and returns what the device was given."""
    real, record = engine.call, tmp_path / "heard.f32"

    def call(command, params, **more):
        if command == "play":
            assert params["playback"]["device"] == "none"
            params["playback"]["record"] = str(more["work"] / "heard.f32")
        result = real(command, params, **more)
        if command == "play":
            record.write_bytes((more["work"] / "heard.f32").read_bytes())
        return result
    monkeypatch.setattr(engine, "call", call)
    return lambda: np.fromfile(record, "<f4").reshape(-1, 2)


def tone(seconds: float) -> np.ndarray:
    t = np.arange(round(seconds * RATE)) / RATE
    return np.stack([0.4 * np.sin(2 * np.pi * 440 * t), 0.2 * np.sin(2 * np.pi * 660 * t)], 1)


def test_a_file_reaches_the_device_sample_by_sample(heard, tmp_path):
    path, audio = tmp_path / "tone.wav", tone(0.7)
    path.write_bytes(encode(audio, RATE, 2))
    done = playback.file(path, times=2, device="none", ahead=0.5)
    got, wanted = heard(), np.concatenate([audio, audio])
    assert done["seconds"] == pytest.approx(1.4) and not done["underruns"] and not done["stopped"]
    fade = RATE // 100 + 1
    assert np.abs(got[fade:len(wanted)] - wanted[fade:]).max() < 1e-5  # also across the ring's edge, and from one time to the next
    assert np.abs(got[:fade]).max() < np.abs(wanted[:fade]).max() and got[0].max() < 0.01  # a soft start
    assert not got[len(wanted):].any()


def test_a_song_sounds_live_as_it_does_in_an_export(heard, song, project):
    made = project(song(NOTES, bars=1))
    live = playback.song(made, device="none", ahead=0.5)
    assert live["source"] == "live" and live["seconds"] == pytest.approx(2.0) and not live["underruns"]
    played = heard()
    done = bounce.run(made, sample_format="float32")
    from conftest import read_wav
    wanted = read_wav(f"{done['folder']}/master.wav")
    assert np.abs(played[1000:len(wanted)] - wanted[1000:]).max() < 1e-6
    assert playback.song(made, device="none", silent=True, ahead=0.5)["source"] == "export"
    assert not heard().any()


def test_some_bars(heard, song, project):
    made = project(song(NOTES, bars=2))
    done = playback.song(made, span=(1920, 3840), device="none", ahead=0.5)
    assert done["seconds"] == pytest.approx(1.0) and heard()[1000:].any()
    with pytest.raises(DawError, match="finished export"):
        playback.song(made, live=True, times=2, device="none")


def test_stopping_fades_out_and_ends_soon(heard, tmp_path, monkeypatch):
    path = tmp_path / "long.wav"
    path.write_bytes(encode(tone(20), RATE, 2))
    real = engine.call

    wait = 1.0

    def call(command, params, **more):
        threading.Timer(wait, more["stop"].touch).start()
        return real(command, params, **more)
    monkeypatch.setattr(engine, "call", call)
    for wait in (1.0, 3.0, 6.0):  # on a slow computer the first stop may come before the first sound
        begun = time.monotonic()
        done = playback.file(path, device="none", ahead=0.5)
        if len(heard()):
            break
    assert done["stopped"] and done["seconds"] < 10 and time.monotonic() - begun < 15 and not done["underruns"]
    got = heard()
    assert not got[-1].any() and np.abs(np.diff(got, axis=0)).max() < 0.05  # no click


def test_ctrl_c_asks_the_worker_to_end(monkeypatch, tmp_path):
    from cli_daw import sandbox
    stop, seen = tmp_path / "stop", []

    class Kernel:
        def WaitForSingleObject(self, process, wait):
            seen.append(stop.exists())
            if len(seen) == 1:
                raise KeyboardInterrupt
            return 0
    monkeypatch.setattr(sandbox, "_k", Kernel())
    assert sandbox._wait(1, 10, stop) and seen == [False, True]
    seen.clear()
    with pytest.raises(KeyboardInterrupt):
        sandbox._wait(1, 10, None)


def test_wrong_requests(daw, tmp_path):
    path = tmp_path / "tone.wav"
    path.write_bytes(encode(tone(0.1), RATE, 2))
    with pytest.raises(DawError, match="turned down"):
        playback.file(path, volume=3, device="none")
    with pytest.raises(DawError, match="nothing to play"):
        playback.file(path, times=0, device="none")
    code, out = daw("play", path, "--bars", "1")
    assert code and "for projects" in out["error"]["message"]
