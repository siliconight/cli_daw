"""Judging the exported audio: faults put in on purpose are found, sound songs are left alone."""

import copy

import numpy as np
import pytest

from cli_daw import assemble, edit, listen, meter
from cli_daw.errors import DawError

RATE = 48000


@pytest.fixture
def piece():
    """Two calm bars and two big ones at 120 BPM: a melody over chords, 8 seconds."""
    song = edit.new_song("x", bpm=120, bars=4)
    song["composition"] = {"plan": {"sections": [
        {"id": "a", "name": "Start", "start_bar": 1, "bars": 2, "energy": 0.3}, {"id": "b", "name": "Peak", "start_bar": 3, "bars": 2, "energy": 1}]}}
    t = np.arange(8 * RATE) / RATE

    def tone(hz, level):
        return np.stack([level * np.sin(2 * np.pi * hz * t)] * 2, 1)
    big = np.where(t < 4, 0.25, 1.0)[:, None]
    parts = {"lead": tone(880, 0.3) * (t >= 4)[:, None], "keys": tone(440, 0.1) * big, "bass": tone(60, 0.2) * big}
    return song, parts


def kinds(song, parts, **change):
    parts = {**parts, **change}
    return {f["kind"] for f in listen.judge(song, sum(parts.values()), parts, RATE)["findings"]}


def test_a_sound_song_has_no_findings(piece):
    assert kinds(*piece) == set()


def test_each_fault_is_found_where_it_is(piece):
    song, parts = piece
    assert {"focus", "technical"} <= kinds(song, parts, keys=parts["keys"] * 12)
    late = np.concatenate([parts["bass"][4 * RATE:] * 3, parts["bass"][4 * RATE:] * 0.1])
    assert "journey" in kinds(song, parts, bass=late)
    wide = parts["keys"] * np.array([1, -1])
    assert "mono" in kinds(song, parts, keys=wide)
    hole = {p: x.copy() for p, x in parts.items()}
    for x in hole.values():
        x[5 * RATE:7 * RATE] = 0
    found = [f for f in listen.judge(song, sum(hole.values()), hole, RATE)["findings"] if f["kind"] == "technical"]
    assert found and found[0]["start_seconds"] == 5
    same = {p: np.concatenate([x[4 * RATE:]] * 2) for p, x in parts.items()}
    assert {"contrast", "journey"} <= kinds(song, same)


def test_it_says_what_it_did_not_judge(piece):
    song, parts = piece
    report = listen.judge(song, sum(parts.values()), parts, RATE)
    assert {"vibe", "feel", "groove", "sound"} == set(report["not_assessed"])
    assert [s["seconds"] for s in report["spectrum"]] == [0, 4] and len(report["parts_share"]) == len(meter.BANDS)
    assert list(report["parts_share"][0]) == ["bass"]
    song.pop("composition")
    with pytest.raises(DawError):
        listen.judge(song, parts["lead"], parts, RATE)


def test_the_mixer_brings_a_buried_melody_out(piece):
    _, parts = piece
    parts = {"lead": parts["lead"] * 0.3, "keys": parts["keys"] * 3}
    faders = {f"{p}-bus": {"gain_db": 0.0} for p in parts}
    before = meter.margin(parts["lead"], parts["keys"])
    assemble._bring_out_melody(faders, parts, sum(parts.values()))
    assert meter.margin(parts["lead"], parts["keys"]) > before + 5 and faders["lead-bus"]["gain_db"] > 0 > faders["keys-bus"]["gain_db"]
    untouched = copy.deepcopy(faders)
    assemble._bring_out_melody(faders, {"lead": parts["lead"] * 20, "keys": parts["keys"]}, None)
    assert faders == untouched


def test_versions_are_compared_at_the_same_loudness(song, project, tmp_path):
    from pathlib import Path

    from cli_daw.wavefile import decode
    loud, soft = song({"a": [(0, 3000, 60, 120)]}), song({"a": [(0, 3000, 60, 40)]})
    soft["project_id"] = "00000000-0000-4000-8000-000000000002"
    made = listen.compare(project(loud), _second(project, soft, tmp_path), tmp_path / "ab")
    a, b = (meter.loudness(decode((Path(made["folder"]) / f"{x}.wav").read_bytes()).samples.astype(float)) for x in "AB")
    assert a == pytest.approx(b, abs=0.3) and Path(made["answer_file"]).is_file()


def _second(project, content, tmp_path):
    from cli_daw.project import Project
    return Project.create(tmp_path / "second", content)


def test_a_part_far_above_the_others_is_reported(piece):
    song, parts = piece
    noise = np.random.default_rng(3)
    ground = {p: noise.standard_normal((8 * RATE, 2)) * 0.01 for p in ("pad", "keys", "bass", "lead")}
    assert "apart" not in kinds(song, ground)
    found = [f for f in listen.judge(song, sum(ground.values()), {**ground, "pad": ground["pad"] * 6}, RATE)["findings"] if f["kind"] == "apart"]
    assert len(found) == 2 and all("pad" in f["observation"] for f in found)
