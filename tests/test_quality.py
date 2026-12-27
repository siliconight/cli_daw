"""The check that every new song and sound goes through."""

import copy
from argparse import Namespace

import numpy as np
import pytest

from cli_daw import listen, quality, repair
from cli_daw.errors import DawError
from cli_daw.fx import commands, vary

RATE = 48000


def noise(seconds=1.0, seed=1):
    x = np.random.default_rng(seed).normal(0, 0.05, (round(seconds * RATE), 1))
    return np.repeat(x, 2, 1)


def test_a_sound_without_a_fault_passes():
    assert quality.effect(noise(), False) == [] == quality.effect(noise(), True)


@pytest.mark.parametrize("spoil, word", [
    (lambda x: x * [1, -0.9], "phone"), (lambda x: x + 0.05, "zero"), (lambda x: x * 0, "silent"), (lambda x: x * np.nan, "numbers"),
    (lambda x: np.repeat(np.sin(np.arange(RATE) * 2 * np.pi * 45 / RATE)[:, None], 2, 1), "small speaker")])
def test_each_fault_is_found_and_named(spoil, word):
    (found,) = quality.effect(spoil(noise()), False)
    assert word in found


def test_a_loop_that_clicks_is_found():
    t = np.arange(RATE) / RATE
    smooth, broken = (np.repeat(0.3 * np.sin(2 * np.pi * hz * t)[:, None], 2, 1) for hz in (300, 300.25))
    assert quality.effect(smooth, True) == [] and "starts over" in quality.effect(broken, True)[0] and quality.effect(broken, False) == []


class _Fake:
    def __init__(self, song):
        self.song, self.saved, self.root, self.head = song, [], None, {"revision": 1}

    def commit(self, song, action):
        self.song = song
        self.saved.append(action)


def _finding(kind, **more):
    return {"kind": kind, "start_seconds": 65, "observation": "The lead stands out.", "why_it_matters": "It may.", **more}


@pytest.fixture
def mixed(monkeypatch, tmp_path):
    project = _Fake({"buses": [{"id": "lead-bus", "gain_db": -4.0}, {"id": "master"}], "tracks": [], "locks": []})
    project.root = tmp_path
    (tmp_path / "renders" / "try").mkdir(parents=True)
    monkeypatch.setattr(repair, "run", lambda p: {"changed": False, "reasons": []})
    monkeypatch.setattr(repair, "_Draft", lambda p, song: Namespace(song=song, draft=True))

    def reports(first, second):
        monkeypatch.setattr(listen, "run", lambda p: {"export": "try", "findings": copy.deepcopy(second if hasattr(p, "draft") else first)})
    return project, reports


def test_a_part_that_stands_apart_is_lowered_a_little(mixed):
    project, reports = mixed
    reports([_finding("apart", part="lead", by=1.2)], [])
    done = quality.song(project)
    assert project.song["buses"][0]["gain_db"] == -5.7 and len(project.saved) == 1 and done["left"] == [] and "1.7 dB softer" in done["fixed"][0]


@pytest.mark.parametrize("second", [[_finding("apart", part="lead", by=0.4)], [_finding("focus")]])
def test_a_move_that_does_not_help_or_harms_is_not_kept(mixed, second):
    project, reports = mixed
    reports([_finding("apart", part="lead", by=9)], second)
    done = quality.song(project)
    assert not project.saved and not (project.root / "renders" / "try").exists() and done == {"fixed": [], "left": ["At 1:05: The lead stands out. It may."]}


def test_a_locked_part_is_left_alone_and_said(mixed):
    project, reports = mixed
    project.song["locks"] = ["lead-bus"]
    reports([_finding("apart", part="lead", by=2)], [])
    assert quality.song(project)["left"] and not project.saved


def test_a_song_survives_a_repair_that_did_not_help(mixed, monkeypatch):
    project, reports = mixed
    reports([], [])

    def fails(p):
        raise DawError("repair_failed", "no")
    monkeypatch.setattr(repair, "run", fails)
    assert quality.song(project) == {"fixed": [], "left": []}


def test_faulty_takes_are_replaced_and_basic_sounds_never_change(tmp_path, monkeypatch):
    def make(name, text, count):
        return commands.make(Namespace(project=str(tmp_path / name), text=text, count=count, seconds=None, name=None, title=name, seed=3), 60)[1]["families"][0]
    clean = make("a", "ui clicks", 2)
    assert clean["replaced_faults"] == 0 and clean["faults"] == []
    monkeypatch.setattr(vary.fx, "each", lambda work, items: [work(i) for i in items])  # one after the other, so that "the first take" is always the same one
    seen = []
    real = quality.effect
    monkeypatch.setattr(vary.quality, "effect", lambda *a: seen.append(1) or (["it is odd"] if len(seen) == 1 else real(*a)))
    assert make("b", "ui clicks", 2)["replaced_faults"] == 1
    monkeypatch.setattr(vary.quality, "effect", lambda *a: ["it is odd"])
    spoiled = make("c", "ui clicks", 2)
    assert spoiled["count"] == 2 and spoiled["faults"] == ["it is odd"]
    assert make("d", "basic laser", 1)["faults"] == []
