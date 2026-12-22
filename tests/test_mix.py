"""The mixer and exports, measured on real renders (milestones 2.3 to 2.5)."""

import json
import wave

import numpy as np
import pytest
from conftest import ORIGIN, read_wav

from cli_daw import bounce, engine

GAIN, LATENCY = "DawFixtureGain", "DawFixtureLatency"
CLICK = [(960, 1, 69, 127)]  # half a sample-exact beat in: one very short, sharp sound


def render(project, **options):
    return bounce.run(project, stems=True, sample_format="float32", **options)


def wav(result, name):
    return read_wav(f"{result['folder']}/{name}")


def edges(audio):
    on = np.concatenate([[False], np.abs(audio).max(1) > 1e-9, [False]])
    changes = np.flatnonzero(on[1:] != on[:-1])
    return changes[::2].tolist(), changes[1::2].tolist()


def test_parallel_paths_line_up_through_a_return(song, project):
    """Dry, a slow insert, and a return with two slow effects behind another bus."""
    content = song({"dry": CLICK, "slow": CLICK, "sent": CLICK})
    content["tracks"][1]["inserts"] = [song.effect(LATENCY, "one")]
    content["tracks"][2]["sends"] = [{"bus": "space", "level_db": 0}]
    content["buses"][:0] = [{"id": "space", "name": "Space", "output": "group", "inserts": [
        song.effect(LATENCY, "two"), song.effect(LATENCY, "three")]}, {"id": "group", "name": "Group", "output": "master"}]
    content["buses"][-1]["inserts"] = [song.effect(LATENCY, "four")]
    result = render(project(content))
    starts, ends = zip(*(edges(wav(result, f"stems/0{i}-{n}.wav")) for i, n in
                         enumerate(["dry", "slow", "sent", "group"], 1)))
    assert starts == ([24000],) * 4 and len(set(map(tuple, ends))) == 1
    master = wav(result, "master.wav")
    assert edges(master)[0] == [24000] and np.abs(master).max() == pytest.approx(4 * 0.25, abs=1e-6)


def test_stems_add_up_to_the_mix(song, project):
    content = song({n: [(i * 480, 1200, 50 + i * 7, 90)] for i, n in enumerate("abc")})
    for i, track in enumerate(content["tracks"]):
        track.update(gain_db=-5.3 * i, pan=(i - 1) * 0.7, sends=[{"bus": "space", "level_db": -4.4}])
    content["buses"].insert(0, {"id": "space", "name": "Space", "output": "master", "gain_db": -2,
                                "inserts": [song.effect(LATENCY, "l")]})
    content["buses"][-1]["gain_db"] = -9
    result = render(project(content))
    assert result["stem_residual_dbfs"] is None or result["stem_residual_dbfs"] < -120
    stems = sum(wav(result, f["file"]) for f in result["files"] if f["role"] == "stem")
    assert np.sqrt(((stems - wav(result, "mix.wav"))**2).mean()) < 1e-6
    assert np.allclose(wav(result, "master.wav"), wav(result, "mix.wav") * 10**(-9 / 20), atol=1e-7)


def test_faders_pan_mute_and_solo(song, project):
    notes = {"a": [(0, 7680, 69, 127)], "b": [(0, 7680, 69, 127)]}
    content = song(notes)
    content["tracks"][0].update(gain_db=-6, pan=-1)
    content["tracks"][1].update(pan=0.5, trim_db=-6)
    result = render(project(content))
    a, b = wav(result, "stems/01-a.wav"), wav(result, "stems/02-b.wav")
    half = 10**(-6 / 20) * 0.25
    assert np.abs(a).max(0) == pytest.approx([half, 0], abs=1e-6)
    assert np.abs(b).max(0) == pytest.approx([half * np.cos(np.pi / 4), half], abs=1e-6)
    content["tracks"][0]["mute"] = True
    muted = render(project(content, "muted"))
    assert muted["tracks_left_out"] == ["a"] and np.array_equal(wav(muted, "mix.wav"), b)
    content["tracks"][0].update(mute=False, solo=True)
    solo = render(project(content, "solo"))
    assert solo["tracks_left_out"] == ["b"] and np.array_equal(wav(solo, "mix.wav"), a)


def test_pre_fader_send_ignores_the_fader(song, project):
    content = song({"a": [(0, 7680, 69, 127)]})
    content["tracks"][0].update(gain_db=-144, sends=[{"bus": "x", "level_db": 0, "position": "pre_fader"}])
    content["buses"].insert(0, {"id": "x", "name": "x", "output": "master"})
    result = render(project(content))
    assert np.abs(wav(result, "stems/01-a.wav")).max() == 0
    assert np.abs(wav(result, "stems/02-x.wav")).max() == pytest.approx(0.25, abs=1e-6)


@pytest.mark.parametrize("control", ["gain", "parameter"])
def test_automation_follows_the_song_not_the_block_size(song, project, control):
    content = song({"a": [(0, 7680, 69, 127)]})
    track = content["tracks"][0]
    # A slow effect in front: automation must still line up with the delayed sound.
    if control == "gain":
        track["inserts"] = [song.effect(LATENCY, "l")]
        track["gain_automation"] = [{"tick": 0, "value": 0}, {"tick": 3840, "value": -144, "step": True}, {"tick": 5760, "value": 0}]
    else:
        track["inserts"] = [song.effect(LATENCY, "l"), song.effect(GAIN, "g", automation=[{"id": 1, "points": [
            {"tick": 0, "value": 0.5, "step": True}, {"tick": 3840, "value": 0, "step": True}, {"tick": 5760, "value": 0.5}]}])]
    made = project(content)
    audio = [wav(render(made, block_size=b), "master.wav") for b in (64, 480, 1023)]
    assert np.array_equal(audio[0], audio[1]) and np.array_equal(audio[0], audio[2])
    level = np.abs(audio[0][:, 0])
    assert level[96_100:143_900].max() < 1e-6 and level[144_032:].min() == pytest.approx(0.25, abs=1e-6)
    if control == "gain":
        assert 0.24 * 10**(-73 / 20) < level[47_990:48_010].max() < 0.26 * 10**(-71 / 20)
        assert np.abs(np.diff(level[:90_000])).max() < 0.001
    else:
        assert level[:96_000].min() == pytest.approx(0.25, abs=1e-6)


def test_tempo_changes_reach_the_engine_exactly(song, project):
    content = song({"a": [(t, 240, 69, 100) for t in range(0, 7680, 960)]})
    content["tempo_map"] = [{"tick": 0, "bpm": 97.3}, {"tick": 2880, "bpm": 141.7}, {"tick": 5760, "bpm": 64}]
    from cli_daw.timeline import Timeline
    clock = Timeline(content)
    starts, ends = edges(wav(render(project(content)), "master.wav"))
    assert starts == [clock.sample(t) for t in range(0, 7680, 960)]
    assert ends == [clock.sample(t + 240) for t in range(0, 7680, 960)]


def test_preview_matches_the_same_bars_of_the_full_song(song, project, daw):
    content = song({"a": [(0, 7000, 60, 100), (4000, 960, 67, 90)]}, bars=4)
    content["buses"][0]["inserts"] = [song.effect(LATENCY, "l")]
    made = project(content)
    full = wav(bounce.run(made), "master.wav")
    code, out = daw("preview", made.root, "--bars", 2)
    assert code == 0 and out["result"]["frames"] == 96_000
    assert np.array_equal(wav(out["result"], "master.wav"), full[96_000:192_000])


def write_wav(path, samples, rate=48000, channels=1):
    with wave.open(str(path), "wb") as f:
        f.setnchannels(channels)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes(np.asarray(samples, "<i2").tobytes())


def test_audio_clips_are_sample_exact(daw, project, song, tmp_path):
    made = project(song({}, bpm=64))
    write_wav(tmp_path / "hit.wav", [16384] * 100)
    original = (tmp_path / "hit.wav").read_bytes()
    daw("track", "add", made.root, "drum", "--audio")
    for bar in (1.25, 2):
        assert daw("clip", made.root, "drum", tmp_path / "hit.wav", "--bar", bar, "--origin", "user-authored")[0] == 0
    made = type(made).open(made.root)
    assert len(made.song["assets"]) == 1 and (tmp_path / "hit.wav").read_bytes() == original
    audio = wav(render(made), "master.wav")
    assert edges(audio) == ([45_000, 180_000], [45_100, 180_100])
    assert (audio[45_000:45_100] == 0.5).all()


@pytest.mark.parametrize("change, code", [({"rate": 44100}, "rate_mismatch"), ({"cut": 60}, "invalid_audio_file"),
                                          ({"cut": 0}, "invalid_audio_file")])
def test_unusable_audio_is_refused(daw, project, song, tmp_path, change, code):
    made = project(song({}))
    daw("track", "add", made.root, "drum", "--audio")
    write_wav(tmp_path / "x.wav", [1] * 100, change.get("rate", 48000))
    if "cut" in change:
        (tmp_path / "x.wav").write_bytes((tmp_path / "x.wav").read_bytes()[:change["cut"]])
    assert daw("clip", made.root, "drum", tmp_path / "x.wav", "--origin", "user-authored")[1]["error"]["code"] == code


def test_failed_export_leaves_nothing_and_keeps_earlier_ones(song, project, monkeypatch):
    made = project(song({"a": [(0, 960, 69, 100)]}))
    first = render(made)
    kept = sorted(p.name for p in (made.root / "renders").iterdir())
    monkeypatch.setattr(bounce, "sha256", lambda p: str(p))  # every copy now looks damaged
    with pytest.raises(Exception, match="not written correctly"):
        render(made)
    assert sorted(p.name for p in (made.root / "renders").iterdir()) == kept == [first["folder"].rsplit("\\", 1)[-1]]


def test_missing_plugin_is_named(song, project, daw):
    content = song({"a": [(0, 960, 69, 100)]})
    content["tracks"][0]["instrument"]["plugin"].update(class_id="0" * 32, name="Lost Synth")
    code, out = daw("bounce", project(content).root)
    assert (code, out["error"]["code"]) == (4, "plugin_missing") and "Lost Synth" in out["error"]["message"]


def test_manifest_and_warnings(song, project):
    made = project(song({"a": [(0, 7680, 69, 127)], "b": []}))
    result = bounce.run(made, with_midi=True)
    text = open(result["folder"] + "/render_manifest.json", encoding="utf-8").read()
    manifest = json.loads(text)
    assert str(made.root)[3:] not in text.replace("\\\\", "\\") and manifest["revision"] == 1
    assert manifest["sources"][0] == {"kind": "pattern", "id": "a-notes", **ORIGIN}
    assert any("cut off" in w for w in manifest["warnings"])


def test_tail(song, project):
    result = bounce.run(project(song({"a": [(0, 7680, 69, 127)]}, tail={"policy": "append", "seconds": 1.5})))
    assert result["frames"] == 192_000 + 72_000 and result["warnings"] == []


def test_engine_checks_the_graph_itself(song, project):
    base = {"sample_rate": 48000, "frames": 100, "ppq": 960, "tempo": [], "outputs": []}
    for nodes, code in (([{"id": "a", "output": "b"}, {"id": "b", "output": "a"}], "graph_cycle"),
                        ([{"id": "a", "output": "x"}], "invalid_graph"), ([{"id": "a"}, {"id": "a"}], "invalid_graph")):
        with pytest.raises(Exception) as e:
            engine.call("render", {**base, "nodes": nodes})
        assert e.value.code == code


def test_project_requests_match_the_published_schema(song, project, monkeypatch, tmp_path):
    import jsonschema
    from pathlib import Path
    schema = json.loads((Path(__file__).parent.parent / "schemas/engine-request.schema.json").read_text())
    real, seen = engine.call, []

    def spy(command, params, *args, **options):
        jsonschema.validate({"protocol": 1, "command": command, "params": params}, schema)
        seen.append(command)
        return real(command, params, *args, **options)
    monkeypatch.setattr(engine, "call", spy)
    content = song({"a": [(0, 960, 69, 100)]})
    content["tracks"][0].update(gain_automation=[{"tick": 0, "value": -1}], sends=[{"bus": "x", "level_db": -3}])
    content["buses"].insert(0, {"id": "x", "name": "x", "output": "master", "inserts": [song.effect(GAIN, "g")]})
    render(project(content))
    assert seen == ["render"]


def test_the_number_of_threads_does_not_change_the_audio(song, project, monkeypatch):
    content = song({f"t{i}": [(j * 480, 400, 50 + i + j, 100) for j in range(8)] for i in range(6)})
    made, real, results = project(content), engine.call, []
    for threads in (1, 2, 8, 8):
        monkeypatch.setattr(engine, "call", lambda cmd, params, *a, n=threads, **k: real(cmd, {**params, "threads": n}, *a, **k))
        results.append(bounce.run(made)["files"][0]["sha256"])
    assert len(set(results)) == 1
