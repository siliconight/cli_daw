"""Mix repair, exports that are used again, and frozen tracks."""

import copy
from pathlib import Path

import numpy as np
import pytest
from conftest import read_wav

from cli_daw import bounce, repair
from cli_daw.errors import DawError
from cli_daw.project import Project

LONG = [(i * 960, 900, 69, 110) for i in range(8)]
LOW = [(i * 960, 900, 64, 110) for i in range(8)]


def master(made):
    return read_wav(f"{made['folder']}/master.wav")


def test_clipping_and_a_covered_melody_are_repaired_without_touching_the_music(song, project):
    content = song({"lead": LONG, "keys": LOW, "pad": LOW})
    content["tracks"][0]["gain_db"] = -4
    content["tracks"][1]["gain_db"] = content["tracks"][2]["gain_db"] = 11
    made = project(content)
    preview = repair.run(made, save=False)
    assert preview["changed"] and not preview["saved"] and made.head["revision"] == 1 and len(list((made.root / "renders").iterdir())) == 1
    done = repair.run(made)
    assert {r["fault"] for r in done["reasons"]} == {"covered", "clipped"}
    assert done["before"]["clipped_samples"] and done["before"]["true_peak_dbtp"] >= 0
    assert done["after"]["clipped_samples"] == 0 and done["after"]["true_peak_dbtp"] <= -0.98
    assert done["after"]["focus_margin_db"] > done["before"]["focus_margin_db"] + 3
    assert all(-repair.LOWER <= v <= repair.RAISE for n, v in done["moves"].items() if n != "master")
    after = copy.deepcopy(Project.open(made.root).song)
    for node in [*after["tracks"], *after["buses"]]:
        node.pop("gain_db", None)
    before = copy.deepcopy(content)
    for node in [*before["tracks"], *before["buses"]]:
        node.pop("gain_db", None)
    assert after == before
    made.undo()
    assert made.song["tracks"][1]["gain_db"] == 11


def test_locks_are_kept_and_a_sound_mix_is_left_alone(song, project):
    content = song({"lead": LONG, "keys": LOW})
    content["tracks"][1]["gain_db"] = -12
    fine = repair.run(project(content))
    assert not fine["changed"] and fine["reasons"] == []
    content["tracks"][1]["gain_db"] = 12
    content["buses"][0]["gain_db"] = -18
    content["locks"] = ["keys"]
    done = repair.run(project(content, "locked"))
    assert set(done["moves"]) == {"lead"} and done["moves"]["lead"] <= repair.RAISE and done["left"]


def test_an_export_is_used_again_until_anything_changes(song, project, daw):
    made = project(song({"a": LONG}))
    first, second = bounce.run(made), bounce.run(made)
    assert not first["reused"] and second["reused"] and second["folder"] == first["folder"] and second["files"] == first["files"]
    fresh = bounce.run(made, fresh=True)
    assert fresh["folder"] != first["folder"] and np.array_equal(master(fresh), master(first))
    assert not bounce.run(made, stems=True)["reused"]
    changed = copy.deepcopy(made.song)
    changed["tracks"][0]["gain_db"] = -3
    made.commit(changed, "quieter")
    assert not bounce.run(made)["reused"]
    made.undo()
    assert bounce.run(made)["reused"]
    for file in made.root.glob("renders/*/master.wav"):
        file.write_bytes(file.read_bytes()[:-3] + b"abc")
    assert not bounce.run(made)["reused"]
    assert "used again" not in str(daw("bounce", made.root)[1]["result"]["warnings"])


def test_a_frozen_track_sounds_the_same_and_thaws_when_its_notes_change(song, project):
    content = song({"a": LONG, "b": LOW})
    content["tracks"][0].update(gain_db=-3, pan=0.4, inserts=[song.effect("DawFixtureLatency", "slow")])
    made = project(content)
    live = master(bounce.run(made, sample_format="float32"))
    done = bounce.freeze(made, "a")
    assert done["revision"] == 2 and made.song["tracks"][0]["instrument"]
    frozen = bounce.run(made, sample_format="float32")
    assert not frozen["reused"] and np.abs(master(frozen) - live).max() < 1e-6 and frozen["warnings"] == bounce.run(project(content, "x"))["warnings"]
    louder = copy.deepcopy(made.song)
    louder["tracks"][0]["gain_db"] = 0  # the fader comes after the recording, so it stays frozen
    made.commit(louder, "louder")
    assert not any("frozen" in w for w in bounce.run(made)["warnings"])
    edited = copy.deepcopy(made.song)
    edited["patterns"]["a-notes"]["notes"][0]["pitch"] = 81
    made.commit(edited, "note")
    result = bounce.run(made)
    assert any("frozen" in w for w in result["warnings"]) and np.abs(master(result)[:9600] - live[:9600]).max() > 0.01
    bounce.unfreeze(made, "a")
    assert "frozen" not in made.song["tracks"][0] and made.song["assets"] == {}
    with pytest.raises(DawError, match="not frozen"):
        bounce.unfreeze(made, "a")


def test_measure_cut_and_reused_as_commands(daw, song, project, tmp_path):
    made = project(song({"a": LONG}))
    file = Path(bounce.run(made)["folder"]) / "master.wav"
    assert daw("measure", file)[1]["result"]["seconds"] == 4
    code, out = daw("cut", file, tmp_path / "loop.wav", "--bars", "1", "--bpm", "120")
    assert code == 0 and out["result"]["frames"] == 96000
    assert daw("reused", file, "--in", tmp_path / "nowhere")[1]["error"]["code"] == "file_missing"
