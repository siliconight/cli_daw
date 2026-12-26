"""Reports about renders: bound to their files, honest about what cannot be said, and never in the way of the project."""

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from cli_daw import edit, evidence, picture, revise, sandbox
from cli_daw.errors import DawError
from cli_daw.files import sha256
from cli_daw.project import Project

RATE = 48000


def sine(hz, amplitude, seconds):
    x = amplitude * np.sin(2 * np.pi * hz * np.arange(round(seconds * RATE)) / RATE)
    return np.stack([x, x], 1)


def write(path: Path, x: np.ndarray) -> None:
    body = x.astype("<f4").tobytes()
    head = b"RIFF" + (36 + len(body)).to_bytes(4, "little") + b"WAVEfmt " + (16).to_bytes(4, "little") + (3).to_bytes(2, "little") + (2).to_bytes(2, "little")
    head += RATE.to_bytes(4, "little") + (RATE * 8).to_bytes(4, "little") + (8).to_bytes(2, "little") + (32).to_bytes(2, "little") + b"data" + len(body).to_bytes(4, "little")
    path.write_bytes(head + body)


@pytest.fixture
def made(tmp_path) -> Project:
    song = edit.new_song("Test", bpm=120, bars=4)
    song["sections"] = [{"id": "calm", "name": "Calm", "start_bar": 1, "bars": 2}, {"id": "storm", "name": "Storm", "start_bar": 3, "bars": 2}]
    return Project.create(tmp_path / "song", song)


def render(project: Project, name: str, **parts: np.ndarray) -> None:
    folder = project.root / "renders" / name
    (folder / "stems").mkdir(parents=True)
    files = []
    for node, x in parts.items():
        role = node if node in ("master", "mix") else "stem"
        file = f"{node}.wav" if role != "stem" else f"stems/{node}.wav"
        write(folder / file, x)
        files.append({"file": file, "role": role, "node": node, "format": "float32", "sha256": sha256(folder / file)})
    (folder / "render_manifest.json").write_text(json.dumps({
        "project_id": project.song["project_id"], "revision": project.head["revision"], "snapshot": project.head["snapshot"], "sample_rate": RATE, "start_frame": 0,
        "frames": len(parts["master"]), "tail": {"policy": "none"}, "files": files}), encoding="utf-8")


CALM = np.concatenate([sine(100, 0.05, 4), sine(100, 0.05, 4) + sine(3000, 0.2, 4)])


def state(project: Project) -> dict[str, str]:
    return {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in project.root.rglob("*") if p.is_file() and "analysis" not in p.parts}


def test_a_report_names_its_render_and_sections_and_touches_nothing(made):
    render(made, "20260101-r1", master=CALM)
    before = state(made)
    report = evidence.analyze(made)
    assert state(made) == before and report["revision"] == 1 and not report["reused"] and report["sources"]["master"]["sha256"]
    calm, storm = report["sources"]["master"]["sections"]
    assert (calm["name"], calm["samples"], storm["samples"]) == ("Calm", [0, 4 * RATE], [4 * RATE, 8 * RATE])
    assert calm["bands"]["bass"] == pytest.approx(-29.0, abs=0.3) and storm["bands"]["presence"] == pytest.approx(-17, abs=0.3)
    assert storm["tone"]["brightness_hz"] > 10 * calm["tone"]["brightness_hz"] and storm["loudness"]["integrated_lufs"] > calm["loudness"]["integrated_lufs"] + 10
    again = evidence.analyze(made)
    assert again["reused"] and again["sources"] == report["sources"]
    assert json.loads((Path(report["folder"]) / "report.json").read_text(encoding="utf-8"))["analysis_id"] == report["analysis_id"]


def test_a_section_and_a_stretch_give_what_the_whole_has_there(made):
    render(made, "20260101-r1", master=CALM)
    whole = evidence.analyze(made)["sources"]["master"]["sections"][1]
    one = evidence.analyze(made, section="storm")["sources"]["master"]
    assert one["samples"] == whole["samples"] and one["bands"]["presence"]["level_db"] == pytest.approx(whole["bands"]["presence"], abs=0.01)
    assert evidence.analyze(made, span=(4, 8))["sources"]["master"]["bands"] == one["bands"]
    short = evidence.analyze(made, span=(1, 1.1))["sources"]["master"]
    assert short["loudness"]["integrated_lufs"] is None and short["loudness"]["status"] == "insufficient_signal"
    for wrong in ({"section": "Finale"}, {"span": (7, 9)}, {"span": (3, 3)}, {"wanted": ["flute"]}, {"render": "..\\x"}, {"profile": "best"}):
        with pytest.raises(DawError):
            evidence.analyze(made, **wrong)


def test_silence_is_said_in_words_and_not_in_numbers(made):
    render(made, "20260101-r1", master=0 * CALM)
    report = evidence.analyze(made)
    master = report["sources"]["master"]
    assert report["warnings"] == ["master is completely silent."] and master["loudness"]["integrated_lufs"] is None and master["tone"]["brightness_hz"] is None
    assert "too quiet to say" in "\n".join(evidence.lines(report)) and evidence.brief(report)["peak_dbfs"] is None


def test_a_changed_file_or_a_stop_leaves_no_report(made, monkeypatch):
    render(made, "20260101-r1", master=CALM)
    path = made.root / "renders" / "20260101-r1" / "master.wav"
    data = path.read_bytes()
    path.write_bytes(data[:-4] + b"\0\0\0\1")
    with pytest.raises(DawError) as e:
        evidence.analyze(made)
    assert e.value.code == "file_changed" and not (made.root / "analysis").exists()
    path.write_bytes(data)

    def stop():
        raise sandbox.Stopped
    monkeypatch.setattr(sandbox, "check_stop", stop)
    with pytest.raises(sandbox.Stopped):
        evidence.analyze(made)
    assert not (made.root / "analysis").exists()


def test_a_full_disk_leaves_no_report(made, monkeypatch):
    render(made, "20260101-r1", master=CALM)

    def full(*_):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(evidence, "promote", full)
    with pytest.raises(OSError):
        evidence.analyze(made)
    assert not list((made.root / "analysis").iterdir())


def test_a_louder_copy_has_the_same_tone_and_a_new_overload_is_never_hidden(made):
    render(made, "20260101-r1", master=CALM)
    render(made, "20260102-r1", master=CALM * 2)
    render(made, "20260103-r1", master=CALM * 7)
    one, two, three = (evidence.analyze(made, n) for n in ("20260101-r1", "20260102-r1", "20260103-r1"))
    found = evidence.compare(one, two)
    assert [c["what"] for c in found["changed"]] == ["loudness"] and found["changed"][0]["change"] == pytest.approx(6.02, abs=0.05) and not found["worse"]
    assert found["gain_for_equal_loudness_db"] == pytest.approx(-6.02, abs=0.05) and [s["section"] for s in found["sections"]] == ["Calm", "Storm"]
    assert any("over full scale" in w for w in evidence.compare(one, three)["worse"])
    same = evidence.compare(one, one)
    assert same["same_audio"] and not same["changed"]


def test_more_bass_is_named_as_more_bass(made):
    render(made, "20260101-r1", master=CALM)
    render(made, "20260102-r1", master=CALM + sine(100, 0.05, 8))
    found = evidence.compare(*(evidence.analyze(made, n) for n in ("20260101-r1", "20260102-r1")))
    assert [c["what"] for c in found["changed"] if c["change"] > 0] == ["bands.bass.level_db"]


def test_the_short_version_stays_short(made):
    song = made.song
    song["sections"] = [{"id": f"s{i}", "name": "N" * 80 + str(i), "start_bar": 1, "bars": 1} for i in range(200)]
    render(made, "20260101-r1", master=CALM, bass=CALM / 2)
    report = evidence.analyze(made, wanted=["all"])
    x = report["sources"]["master"]["sections"][0]
    report["sources"]["master"]["sections"] = [{**x, "name": "N" * 80 + str(i)} for i in range(200)]
    assert len(json.dumps(evidence.brief(report))) < 6000 and evidence.brief(report, "bass")["part"] == "bass" and evidence.brief(report, "", "N" * 80 + "3")["loudness_lufs"]
    with pytest.raises(DawError):
        evidence.brief(report, "flute")


@pytest.fixture
def band(song, project):
    note = [(i * 960, 900, 69, 100) for i in range(8)]
    content = song({"kick-1": note, "bass-1": note, "lead-1": note})
    for track in content["tracks"]:
        name = track["id"][:-2]
        track.update(output=f"{name}-bus", gain_db=-20)
        content["buses"].insert(0, {"id": f"{name}-bus", "name": name, "output": "master"})
    return project(content)


def test_a_change_proves_itself(band):
    first = revise.measured(band)
    assert set(first["sources"]) == {"master", "mix", "kick-bus", "bass-bus", "lead-bus"} and revise.measured(band)["reused"]
    done = revise.prove(band, "louder bass")
    (wish,) = done["proof"]["wishes"]
    assert wish["as_asked"] and wish["part"] == "bass" and wish["after"] - wish["before"] == pytest.approx(3, abs=0.1)
    assert not done["proof"]["corrections"] and not done["proof"]["got_worse"] and not done["proof"]["parts_that_also_changed"] and band.head["revision"] == done["revision"]


def test_a_master_that_becomes_too_loud_is_turned_down(band):
    from cli_daw.song import find
    song = band.song
    find(song, "bass-1")["gain_db"] = 11
    band.commit(song, "Loud")
    revise.measured(band)
    done = revise.prove(band, "much louder bass")
    assert done["proof"]["wishes"][0]["as_asked"] and "too loud for a clean file" in done["proof"]["corrections"][0] and not done["proof"]["got_worse"]
    assert evidence.kept(band)["sources"]["master"]["loudness"]["true_peak_dbtp"] == pytest.approx(-1, abs=0.2)


def test_a_change_that_does_not_arrive_is_corrected_at_most_twice(band, monkeypatch):
    revise.measured(band)
    real, steps = revise._apply, []

    def weak(project, song, change):
        steps.append(change)
        return real(project, song, revise.Change(change.kind, change.amount / 10, change.parts))
    monkeypatch.setattr(revise, "_apply", weak)
    done = revise.prove(band, "louder bass")
    assert len(steps) == 3 and len(done["proof"]["corrections"]) == 2 and done["proof"]["wishes"][0]["as_asked"] is False
    assert "NOT as asked" in "\n".join(revise.said(done["proof"]))


def test_without_an_earlier_report_nothing_is_claimed(band):
    done = revise.prove(band, "louder bass")
    assert not done["proof"]["compared"] and "wishes" not in done["proof"] and evidence.kept(band)


def test_the_picture_shows_the_right_place_and_level(made):
    x = np.concatenate([sine(100, 0.05, 4), sine(3000, 0.05, 4)])[:, :1]
    power = picture.spectrogram(x, RATE)
    edges = np.geomspace(picture.LOW, picture.TOP, picture.HIGH + 1)
    for column, hz in ((200, 100), (1000, 3000)):
        assert edges[power[:, column].argmax()] == pytest.approx(hz, rel=0.06)
        assert 10 * np.log10((10 ** (power[:, column] / 10) * np.diff(edges)).sum()) == pytest.approx(-29.03, abs=0.2)
    assert np.isneginf(picture.spectrogram(0 * x, RATE)).all() and picture.spectrogram(x[:1000], RATE).shape == (picture.HIGH, picture.WIDE)


def test_the_page_holds_no_foreign_code(made):
    song = made.song
    song["name"] = song["sections"][0]["name"] = "</script><script>alert(1)</script>"
    made.commit(song, "Names")
    render(made, "20260101-r2", master=CALM)
    page = picture.draw(made, evidence.analyze(made)).read_text(encoding="utf-8")
    assert "<script>alert" not in page and page.count("<script>") == 1 and "http" not in page.replace("http://www.w3.org/2000/svg", "")
    assert not any(f"@{word}" in page for word in ("TITLE", "ROWS", "DATA", "IMAGE", "STOPS"))


def test_a_track_inside_a_group_is_measured_only_with_its_whole_group(band):
    song = band.song
    second = json.loads(json.dumps(next(t for t in song["tracks"] if t["id"] == "lead-1")))
    for track, name in ((second, "Hollow guitar"), (next(t for t in song["tracks"] if t["id"] == "lead-1"), "Solid guitar")):
        track["name"] = name
    song["tracks"].append({**second, "id": "lead-2", "clips": [{**c, "id": f"{c['id']}-again"} if "id" in c else c for c in second["clips"]]})
    band.commit(song, "Two guitars")
    revise.measured(band)
    both = revise.prove(band, "louder guitars")["proof"]["wishes"]
    assert [(w["part"], w["as_asked"]) for w in both] == [("lead", True)]
    one = revise.prove(band, "softer hollow, louder drums")["proof"]
    assert "not measured" in one["wishes"][0]["note"] and one["wishes"][0]["as_asked"] is None and one["wishes"][1]["part"] == "kick"
    assert all(isinstance(line, str) for line in revise.said(one))


@pytest.mark.parametrize("words", ["louder bass", "softer drums", "brighter lead", "deeper bass", "wider lead", "faster", "darker"])
def test_every_kind_of_wish_can_be_proved(band, song, words, monkeypatch):
    plain = {k: v for k, v in song.effect("DawFixtureGain", "x").items() if k != "id"}  # stands in for an EQ, so no change of tone arrives
    monkeypatch.setattr(revise.edit, "airwindows_spec", lambda *_: plain)
    monkeypatch.setattr(revise, "_setting", lambda _, node, effect: (node.setdefault("inserts", [{"id": "own"}])[0], dict(revise.airwindows.EFFECTS[effect])))
    revise.measured(band)
    proof = revise.prove(band, words)["proof"]
    assert proof["compared"] and len(proof["wishes"]) == 1 and revise.said(proof)
