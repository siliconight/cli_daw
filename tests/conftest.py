from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import mido
import numpy as np
import pytest

from cli_daw import edit
from cli_daw.catalog import Catalog
from cli_daw.cli import main
from cli_daw.project import Project

RATE = 48000


@pytest.fixture(scope="session")
def plugins() -> Path:
    folder = Path(os.environ.get("CLI_DAW_BIN", "")) / "fixtures"
    if not folder.is_dir():
        pytest.fail("Fixture plugins are not built. Run: python scripts/dev.py all")
    return folder


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch) -> Path:
    """Every test gets its own application folder, away from the real one."""
    folder = tmp_path / "home"
    monkeypatch.setenv("CLI_DAW_HOME", str(folder))
    monkeypatch.setenv("CLI_DAW_LIBRARY", str(tmp_path / "CLI DAW"))  # never the Documents of whoever runs the tests
    monkeypatch.setenv("CLI_DAW_POWER", "full")  # the limits hold for the whole process, which is all the tests here
    return folder


@pytest.fixture
def daw(capsys):
    def run(*args):
        code = main([*map(str, args), "--json"])
        return code, json.loads(capsys.readouterr().out)
    return run


@pytest.fixture
def approve(daw, plugins):
    def run(*names):
        for name in names:
            daw("plugins", "approve", plugins / f"{name}.vst3")
    return run


@pytest.fixture
def copy_plugin(plugins, tmp_path):
    def run(name: str) -> Path:
        return Path(shutil.copytree(plugins / f"{name}.vst3", tmp_path / "vst3" / f"{name}.vst3"))
    return run


@pytest.fixture
def midi_file(tmp_path):
    def write(events, bpm=120, ppq=960, name="song.mid") -> Path:
        """events: (tick, mido message). Times are absolute."""
        track = mido.MidiTrack([mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(bpm))])
        now = 0
        for tick, message in sorted(events, key=lambda e: e[0]):
            track.append(message.copy(time=tick - now))
            now = tick
        song = mido.MidiFile(ticks_per_beat=ppq)
        song.tracks.append(track)
        song.save(tmp_path / name)
        return tmp_path / name
    return write


def note(start, length, pitch=69, velocity=127):
    return [(start, mido.Message("note_on", note=pitch, velocity=velocity)),
            (start + length, mido.Message("note_off", note=pitch))]


def read_wav(path) -> np.ndarray:
    data = Path(path).read_bytes()
    if int.from_bytes(data[20:22], "little") == 3:
        return np.frombuffer(data[58:], "<f4").reshape(-1, 2).astype(float)
    raw = np.frombuffer(data[44:44 + int.from_bytes(data[40:44], "little")], np.uint8).reshape(-1, 3)
    wide = np.zeros((len(raw), 4), np.uint8)
    wide[:, 1:] = raw
    return (wide.view("<i4")[:, 0] / 2**31).reshape(-1, 2)


ORIGIN = {"category": "user-authored", "source": "test"}


@pytest.fixture(scope="session")
def approved(plugins, tmp_path_factory) -> Path:
    """A plugin list with the well-behaved fixtures approved once for the whole run."""
    catalog = Catalog(tmp_path_factory.mktemp("catalog") / "catalog.json")
    for name in ("DawFixtureSynth", "DawFixtureGain", "DawFixtureLatency"):
        assert catalog.approve(plugins / f"{name}.vst3")["status"] == "ready"
    return catalog.path


@pytest.fixture
def song(approved, home):
    """Builds a song of fixture synths. notes: track -> [(tick, duration, pitch, velocity)]."""
    home.mkdir(exist_ok=True)
    shutil.copyfile(approved, home / "catalog.json")
    ids = {c["name"]: c["class_id"] for item in Catalog(approved).plugins.values() for c in item["classes"]}

    def build(notes, *, bars=2, bpm=120, **settings):
        result = {**edit.new_song("test", bpm=bpm, bars=bars), **settings}
        for name, events in notes.items():
            result["patterns"][f"{name}-notes"] = {"length_ticks": bars * 3840, "origin": ORIGIN, "notes": [
                {"tick": t, "duration": d, "pitch": p, "velocity": v} for t, d, p, v in events]}
            result["tracks"].append({
                "id": name, "name": name, "type": "instrument", "output": "master",
                "instrument": {"plugin": build.plugin("DawFixtureSynth")},
                "clips": [{"id": f"{name}-clip", "start_tick": 0, "length_ticks": bars * 3840,
                           "pattern": f"{name}-notes"}]})
        return result
    build.plugin = lambda name: {"class_id": ids[name], "name": name}
    build.effect = lambda name, key, **more: {"id": key, "plugin": build.plugin(name), **more}
    return build


@pytest.fixture
def project(tmp_path):
    def create(content, name="song") -> Project:
        return Project.create(tmp_path / name, content)
    return create
