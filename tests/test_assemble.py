"""The sound library, building a whole project, and changing one layer of it."""

import copy
import json
from types import SimpleNamespace

import numpy as np
import pytest

from cli_daw import assemble, bounce, brief, compose, edit, meter, production, sounds
from cli_daw.errors import DawError
from cli_daw.project import Project

RATE = 48000


def measured(bands=(-20, -8, -3, -10, -18), **more):
    return {"lufs": -20.0, "peak": -8.0, "attack_ms": 40, "bands": list(bands), "width": -10.0, "sustain": -3.0,
            "release": -30.0, "velocity": 5.0, "tuned": 0.95, **more}


def make_library(count=6):
    shapes = {"kick": (-1, -8, -20, -30, -40), "bass": (-2, -6, -12, -25, -40), "hat": (-50, -40, -20, -5, -2)}
    library = {"version": sounds.VERSION, "sounds": {}}
    for r, role in enumerate(sounds.ROLES):
        for i in range(count):
            bands = [b - i * (k - 2) for k, b in enumerate(shapes.get(role, (-20, -8, -3, -10, -18)))]
            library["sounds"][f"{r:02}{i:02}" + "0" * 60] = {
                "synth": f"Synth {i % 3}", "name": f"{role} {i}", "roles": [role], "tags": ["soft" if i % 2 else "aggressive", "poly"],
                "file": f"{role}{i}.h2p", "license": "test", "problems": {},
                "measured": {role: measured(bands, attack_ms=10 + 60 * i)}}
    return library


def tone(seconds, *partials, decay=0.0, rate=RATE):
    t = np.arange(int(seconds * rate)) / rate
    mono = sum(a * np.sin(2 * np.pi * f * t) for f, a in partials) * np.exp(-decay * t)
    return np.stack([mono, mono], 1)


# Library

def test_measurements_tell_good_sounds_from_bad():
    a4 = 440 * 2 ** ((sounds.PITCH["bass"][0] - 69) / 12)
    good = sounds.analyze(tone(3, (a4, 0.3), (2 * a4, 0.1)), "bass")
    assert good["tuned"] > 0.95 and sounds.problem("bass", good) is None
    wrong = sounds.analyze(tone(3, (a4 * 1.06, 0.3)), "bass")
    assert "tune" in sounds.problem("bass", wrong)
    assert sounds.problem("lead", sounds.analyze(np.zeros((RATE * 3, 2)), "lead")) == "almost silent"
    assert sounds.problem("kick", sounds.analyze(tone(2, (55, 0.8), decay=25), "kick")) is None
    assert sounds.problem("kick", sounds.analyze(tone(2, (3000, 0.8), decay=25), "kick")) == "no low end"
    assert sounds.problem("snare", sounds.analyze(tone(2, (300, 0.5)), "snare")) == "not a short hit"


def test_a_presets_own_notes_are_read(tmp_path):
    def h2p(name, categories, features="", character="Warm"):
        path = tmp_path / f"{name}.h2p"
        path.write_text(f"/*@Meta\n\nCategories:\n'{categories}'\n\nFeatures:\n'{features}'\n\nCharacter:\n'{character}'\n*/\n\n"
                        "#AM=TyrellN6\n", encoding="latin-1")
        return sounds.describe(path)
    found = h2p("Slow Dawn", "Pads:Airy", character="Soft, Dark")
    assert found["roles"] == ["pad", "texture"] and {"soft", "dark", "airy"} <= set(found["tags"])
    assert h2p("Boom", "Drums:Kicks")["roles"] == ["kick"]
    assert h2p("Runner", "Bass", features="BPM") is None
    assert h2p("Night Arp", "Leads") is None
    (tmp_path / "Leads").mkdir()
    (tmp_path / "Leads" / "Dark One.fxp").write_bytes(b"x")
    assert sounds.describe(tmp_path / "Leads" / "Dark One.fxp")["roles"] == ["lead"]


def test_search_is_strict_about_what_to_avoid():
    library = make_library()
    assert all("aggressive" not in s["tags"] for s in sounds.rank(library, "lead", avoid=["aggressive"]))
    assert sounds.rank(library, "lead", mood=["serene"])[0]["name"] in {"lead 1", "lead 3", "lead 5"}
    assert {s["synth"] for s in sounds.rank(library, "pad", synths=["Synth 1"])} == {"Synth 1"}
    with pytest.raises(DawError) as e:
        sounds.choose(library, "lead", 1, "x", avoid=["aggressive", "soft"])
    assert e.value.code == "no_sound_for_role" and "scan" in e.value.hint  # it never substitutes something else


def test_layers_differ_and_repeat_with_their_seed():
    library = make_library()
    for seed in range(8):
        first = [s["id"] for s in sounds.choose(library, "pad", 3, str(seed))]
        assert len(set(first)) == 3 and first == [s["id"] for s in sounds.choose(library, "pad", 3, str(seed))]
    assert len({sounds.choose(library, "pad", 1, str(n))[0]["id"] for n in range(20)}) >= 3


def test_no_synth_dominates_a_song():
    library = make_library(12)
    for seed in range(6):
        score = compose.write(compose.complete({"template": "trip-hop", "seed": seed, "minutes": 2, "band": "layered"}))
        chosen = assemble.choose_sounds(score, library)
        for layers in chosen.values():
            assert len({s["synth"] for s in layers}) == min(3, len(layers))
        played = [s["synth"] for p, layers in chosen.items() if p not in compose.DRUMS for s in layers]
        assert max(played.count(s) for s in played) <= len(played) * 0.45


def test_no_library_gives_a_next_step(daw, tmp_path):
    code, out = daw("compose", tmp_path / "x", "ambient, 30 seconds")
    assert code != 0 and out["error"]["code"] == "no_sounds"
    assert "presets scan" in out["error"]["next_step"] and not (tmp_path / "x").exists()


# Building a project

@pytest.fixture
def studio(song, home, monkeypatch):
    """A library of invented sounds that all play through the fixture synth."""
    (home / "sounds.json").write_text(json.dumps(make_library()), encoding="utf-8")
    monkeypatch.setattr(assemble, "_instrument", lambda project, sound: {"plugin": song.plugin("DawFixtureSynth")})


WISHES = {"template": "trip-hop", "seed": 4, "minutes": 0.8, "band": "layered"}


def music(song):
    return {t["id"]: [(c["start_tick"], song["patterns"][c["pattern"]]) for c in t["clips"]] for t in song["tracks"]}


def test_a_song_is_built_and_plays(studio, tmp_path):
    project, result = assemble.build(tmp_path / "song", dict(WISHES))
    song = project.song
    assert len(result["warnings"]) == 2 and all("not installed" in w for w in result["warnings"])
    assert {b["id"] for b in song["buses"]} >= {"pad-bus", "bass-bus", "kick-bus", "master"}
    assert song["composition"]["spec"]["seed"] == 4 and song["composition"]["originality"]["checked"]
    assert song["length_ticks"] == song["composition"]["plan"]["bars"] * 3840
    assert Project.open(project.root).song == song
    done = bounce.run(project, stems=True, sample_format="float32", with_midi=True)
    assert done["stem_residual_dbfs"] < -100 and not done["files"][0]["silent"]
    assert any(f["role"] == "midi" for f in done["files"])


def test_building_twice_gives_the_same_song(studio, tmp_path):
    songs = [assemble.build(tmp_path / n, {**WISHES, "title": "Same"}, balance=False)[0].song for n in "ab"]
    for song in songs:
        song.pop("project_id")
        song["composition"].pop("originality")  # the second one knows about the first
    assert songs[0] == songs[1]


def test_the_whole_orchestra_plays_through_one_plate(song, studio, tmp_path, monkeypatch):
    from cli_daw import meter
    monkeypatch.setattr(production, "plate", lambda project: [{"id": "plate-reverb", "plugin": song.plugin("DawFixtureGain")}])
    project, _ = assemble.build(tmp_path / "song", {**WISHES, "band": "orchestra"})
    buses = {b["id"]: b for b in project.song["buses"]}
    plate, master = buses.pop("plate"), buses.pop("master")
    assert plate["output"] == "master" and "sends" not in plate and master["id"] == project.song["buses"][-1]["id"]
    for bus in buses.values():  # everybody alike, so it is one room and not a place for each part
        assert [s["level_db"] for s in bus["sends"] if s["bus"] == "plate"] == [0], bus["id"]
    score = compose.write(project.song["composition"]["spec"])
    peak = max(score.sections, key=lambda s: s.energy)
    heard = assemble._listen(project, assemble._excerpt(project.song, peak, peak.bars), stems=True)
    wet = meter.loudness(heard.pop("plate"))
    assert wet - meter.loudness(sum(heard.values())) == pytest.approx(score.base["plate"], abs=1.5)


def test_recorded_players_are_not_treated_like_synths(tmp_path, monkeypatch):
    """A melody with a synth's bright EQ stood apart from the strings around it: harsh, and as if it were in another place."""
    monkeypatch.setattr(edit, "airwindows_spec", lambda project, effect, settings: {"effect": effect, "settings": settings})

    def curve(part, **more):
        layer = {"tags": [], "m": measured((-20, -8, -3, -30, -50)), **more}
        chain = assemble._strip(None, part, [layer], [])
        return [production.eq_db(next(i for i in chain if i["effect"] == "Parametric")["settings"][k]) for k in ("low", "high", "treble")]
    lead, others = curve("lead", recorded="x"), [curve(p, recorded="x") for p in ("pad", "horns", "winds", "keys")]
    assert max(lead) <= 1.1 and min(lead) >= -7.1 and lead[2] < 0 and max(abs(v) for c in others for v in c) <= 2.1
    assert all(abs(a - b) <= 3 for c in others for a, b in zip(lead, c))  # in front, and still in the same picture
    assert curve("counter", recorded="x") == lead
    assert curve("lead")[1] == pytest.approx(6, abs=0.1)  # a synth keeps its bright strip


def test_other_bands_get_no_plate(studio, tmp_path, monkeypatch):
    monkeypatch.setattr(production, "plate", lambda project: pytest.fail("only an orchestra has one"))
    assemble.build(tmp_path / "song", dict(WISHES), balance=False)


def test_balancing_reaches_the_target_levels(studio, tmp_path):
    from cli_daw import meter
    project, _ = assemble.build(tmp_path / "song", dict(WISHES))
    score = compose.write(project.song["composition"]["spec"])
    peak = max(score.sections, key=lambda s: s.energy)
    heard = assemble._listen(project, assemble._excerpt(project.song, peak, peak.bars), stems=True)
    levels = score.base["levels"]
    for part in ("pad", "keys", "lead", "snare"):
        assert meter.loudness(heard[f"{part}-bus"]) == pytest.approx(levels[part], abs=2.5), part


def test_layers_are_levelled_as_they_are_played(studio, tmp_path, monkeypatch):
    project, _ = assemble.build(tmp_path / "song", dict(WISHES), balance=False)
    song = copy.deepcopy(project.song)
    rng = np.random.default_rng(1)
    noise = rng.normal(0, 0.1, (RATE * 2, 2))
    # The second pad layer comes out 20 dB weaker than the first, whatever was measured before.
    monkeypatch.setattr(assemble, "_listen", lambda project, short, stems: {
        t["id"]: noise * (0.1 if t["id"] == "pad-2" else 1) for t in short["tracks"]})
    score = compose.write(song["composition"]["spec"])
    assemble._even(project, song, score, assemble.choose_sounds(score, make_library()))
    gain = {t["id"]: t["gain_db"] for t in song["tracks"]}
    before = {t["id"]: t["gain_db"] for t in project.song["tracks"]}
    assert gain["pad-1"] == before["pad-1"] and gain["pad-2"] == pytest.approx(gain["pad-1"] - 3 + 20, abs=0.2)
    assert gain["pad-3"] == pytest.approx(gain["pad-1"] - 4, abs=0.2) and gain["kick-2"] == before["kick-2"]


@pytest.mark.parametrize("layer", ["drums", "melody", "bass"])
def test_changing_one_layer_leaves_the_rest(studio, tmp_path, layer):
    project, _ = assemble.build(tmp_path / "song", dict(WISHES), balance=False)
    before = copy.deepcopy(project.song)
    result = assemble.vary(project, layer)
    after = project.song
    changed = {k.rpartition("-")[0] for k, v in music(after).items() if v != music(before)[k]}
    assert result["clips_changed"] and changed and changed <= set(compose.PARTS_OF[layer])
    assert after["buses"] == before["buses"]
    assert [{**t, "clips": []} for t in after["tracks"]] == [{**t, "clips": []} for t in before["tracks"]]


def test_vary_respects_locks_and_older_songs(studio, tmp_path):
    project, _ = assemble.build(tmp_path / "song", dict(WISHES), balance=False)
    song = copy.deepcopy(project.song)
    song["locks"] = ["kick-1"]
    project.commit(song, "lock")
    with pytest.raises(DawError):
        assemble.vary(project, "drums")
    assert project.song == song
    older = copy.deepcopy(song)
    older["locks"] = []
    older["composition"]["plan"]["sections"][1]["bars"] += 4
    project.commit(older, "older")
    with pytest.raises(DawError) as e:
        assemble.vary(project, "melody")
    assert e.value.code == "composer_changed"


def test_the_commands_work_together(studio, daw, tmp_path):
    code, out = daw("compose", tmp_path / "s", "slow dark trip-hop, 45 seconds", "--seed", 3, "--no-balance")
    assert code == 0 and out["result"]["spec"]["bpm"] == 70
    assert daw("vary", tmp_path / "s", "drums", "--seed", 9)[1]["result"]["seed"] == 9
    assert daw("originality", tmp_path / "s")[1]["result"]["note"]
    assert daw("presets", "search", "--role", "pad", "--mood", "warm")[1]["result"]["sounds"]
    # A second song leaves out the sounds of the first.
    _, second = daw("compose", tmp_path / "t", "slow dark trip-hop, 45 seconds", "--plan")
    assert second["result"]["plan"]["sections"] and not (tmp_path / "t").exists()


def test_the_bass_becomes_a_sub_when_it_should():
    def shape(template="trip-hop", **wish):
        score = compose.write(compose.complete({"template": template, "seed": 3, "minutes": 1, "band": "layered", "sounds": wish}))
        chosen = assemble.choose_sounds(score, make_library())
        form = assemble.bass_shape(score, assemble._real(score))
        return form, assemble._sub_layer(score, form), len(chosen["bass"])
    assert shape() == ("split", 0, 3)
    assert shape("synthwave") == ("split", 2, 3)  # the riff keeps its tone
    assert shape(bass="sub") == ("pure", 0, 1)
    assert shape(bass="open") == ("open", None, 3)
    assert shape("ambient", keys="earthy-piano") == ("pure", 0, 1)  # the piano already fills the range above
    assert shape("ambient", recorded="none") == ("split", 0, 2)
    assert shape(recorded="none", bass="sub") == ("pure", 0, 1)
    assert brief.read("trip-hop with a deep bass")[0]["sounds"] == {"bass": "sub"}
    three = [{"tags": [], "m": {}}] * 3
    assert [assemble._drop(three, i, 0) for i in range(3)] == [5, 0, 3]


def test_a_piano_strikes_chords_that_a_pad_would_hold():
    score = compose.write(compose.complete({"template": "trip-hop", "seed": 3, "minutes": 1, "band": "layered"}))
    section, bar = score.sections[1], score.meter.steps * compose.STEP
    held = [{"tick": 5, "duration": 4 * bar - 10, "pitch": 60, "velocity": 70}]
    struck = assemble._struck(held, section, score.meter)
    assert [n["tick"] for n in struck] == [5, *(b * bar for b, _, _ in section.chords if 0 < b < 4)]
    assert all(a["tick"] + a["duration"] < b["tick"] for a, b in zip(struck, struck[1:]))


def test_tall_peaks_are_turned_down_before_the_preamp(studio, tmp_path, monkeypatch):
    project, _ = assemble.build(tmp_path / "song", dict(WISHES), balance=False)
    song, score = copy.deepcopy(project.song), compose.write(project.song["composition"]["spec"])
    for bus in song["buses"][:-1]:
        bus["inserts"] = [{"id": "preamp"}]
    chosen = assemble.choose_sounds(score, make_library())
    chosen["lead"] = [{**s, "recorded": "x"} for s in chosen["lead"]]
    chosen["kick"] = [{**s, "recorded": "x"} for s in chosen["kick"]]
    level = {"lead-bus": 0.0, "kick-bus": 0.0, "pad-bus": 0.0, "bass-bus": -9.0}  # dBFS at the strip
    monkeypatch.setattr(assemble, "_listen", lambda project, short, stems: {
        b["id"]: np.full((RATE, 2), 10 ** ((level.get(b["id"], -30.0) - 24) / 20)) for b in short["buses"][:-1]})
    assemble._drive(project, song, score, chosen)
    trim = {b["id"]: b.get("trim_db", 0) for b in song["buses"]}
    assert trim["lead-bus"] == assemble.PEAK_REAL and trim["kick-bus"] == assemble.PEAK_REAL_DRUM
    assert trim["pad-bus"] == assemble.PEAK_SYNTH and trim["bass-bus"] == trim["keys-bus"] == 0


def test_the_limiter_may_not_crush_the_peaks(monkeypatch):
    for peak, expected in ((-8.0, 2.0), (-3.0, 2.0), (1.3, -2.0)):
        monkeypatch.setattr(assemble, "_listen", lambda *a, **k: {"master": np.full((RATE, 2), 10 ** (peak / 20))})
        master = {"inserts": [{"id": "glue"}, {"id": "limiter"}], "trim_db": 2.0}
        short = {"buses": [{"id": "master"}]}
        assemble._spare_peaks(None, short, master, 1.0)
        assert master["trim_db"] == pytest.approx(expected) and [i["id"] for i in short["buses"][-1]["inserts"]] == ["glue"]


def test_parts_that_are_bare_or_dry_are_reported():
    song = {"buses": [{"id": "pad-bus", "inserts": [1], "sends": [1]}, {"id": "keys-bus", "inserts": [], "sends": [1]},
                      {"id": "lead-bus", "inserts": [1]}, {"id": "kick-bus", "inserts": [1]}, {"id": "space"}, {"id": "master"}]}
    assert assemble.dry_parts(song) == ["keys has no drive or tone shaping", "lead has no room around it"]


def test_a_tone_that_moves_is_told_from_a_plain_one():
    import numpy as np
    t = np.arange(48000 * 2) / 48000
    low, high = np.sin(2 * np.pi * 220 * t), np.sin(2 * np.pi * 2200 * t)
    still, moving = low + 0.3 * high, low + 0.3 * high * (1.1 + np.sin(2 * np.pi * 1.5 * t))
    assert sounds._moves(np.stack([still] * 2, 1), 48000) < 0.2 < 2 < sounds._moves(np.stack([moving] * 2, 1), 48000)


def test_the_echo_keeps_time_with_the_song(monkeypatch):
    """The formula is the effect's own: its tape holds 88200 samples and runs at 1 + 25 * time ** 4."""
    class Song:
        song = {"sample_rate": 48000}
    monkeypatch.setattr(production.edit, "airwindows_spec", lambda project, name, settings: {"effect": name, **settings})
    for bpm in (60, 77, 78, 100, 136, 180):
        for rate in (44100, 48000, 96000):
            Song.song["sample_rate"] = rate
            tape, *cuts = production.echo(Song, bpm)
            assert "highpass" in cuts[0] and "frequency" in cuts[1]  # only the wet sound loses its lows and highs
            heard = 88200 * int(rate / 44100) / (1 + 25 * tape["time"] ** 4) / rate
            assert heard == pytest.approx(production.echo_seconds(bpm), abs=0.001)
            assert heard / (60 / bpm) == pytest.approx(0.5 if bpm < 78 else 0.75, abs=0.01)


def test_melodies_and_chords_are_echoed(song, studio, tmp_path, monkeypatch):
    monkeypatch.setattr(production, "echo", lambda project, bpm: [{"id": "tape-echo", "plugin": song.plugin("DawFixtureGain")}])
    project, _ = assemble.build(tmp_path / "song", dict(WISHES), balance=False)
    buses = {b["id"]: b for b in project.song["buses"]}
    assert "pan_automation" in buses["echo"]
    fed = {k for k, b in buses.items() if any(s["bus"] == "echo" for s in b.get("sends", []))}
    assert "lead-bus" in fed and not fed & {"kick-bus", "bass-bus", "snare-bus", "echo", "master"}


@pytest.mark.parametrize("band", ["electric", "machines"])
def test_a_bare_synth_never_stands_dry_over_players_in_a_room(song, studio, tmp_path, monkeypatch, band):
    monkeypatch.setattr(production, "echo", lambda project, bpm: [{"id": "tape-echo", "plugin": song.plugin("DawFixtureGain")}])
    monkeypatch.setattr(production, "plate", lambda project: [{"id": "plate-reverb", "plugin": song.plugin("DawFixtureGain")}])
    monkeypatch.setattr(production, "room", lambda project: [{"id": "room", "plugin": song.plugin("DawFixtureGain")}])
    project, _ = assemble.build(tmp_path / "song", {**WISHES, "band": band, "sounds": {"recorded": "none"} if band == "machines" else {}}, balance=False)
    buses = {b["id"]: {s["bus"]: s["level_db"] for s in b.get("sends", [])} for b in project.song["buses"]}
    assert buses["lead-bus"]["echo"] == assemble.ECHOES["lead"]
    if band == "electric":  # a small room that suits a piano, and one more place that both share
        assert buses["lead-bus"]["far"] == assemble.FAR["lead"] > buses["keys-bus"]["far"] and buses["keys-bus"]["echo"] < assemble.ECHOES["keys"]
    else:
        assert "far" not in buses


def test_swells_change_the_tone_and_keep_the_average(monkeypatch):
    monkeypatch.setattr(edit, "airwindows_spec", lambda project, effect, settings: {"effect": effect})
    curve = [{"tick": 0, "value": -5}, {"tick": 960, "value": 0}, {"tick": 1920, "value": 0}, {"tick": 2880, "value": -5}]
    made = {}
    for part, amount in assemble.BRIGHTENS.items():
        bus = {"id": f"{part}-bus", "gain_automation": curve, "inserts": [{"id": "strip"}]}
        assemble._effort(None, bus, amount)
        assert [i["id"] for i in bus["inserts"]] == ["strip", f"{part}-bus-effort"]
        db = [48 * (p["value"] - 0.5) + assemble.SHELF_LIFT for p in bus["inserts"][-1]["automation"][0]["points"]]
        assert db[1] > 0 > db[0] and [p["tick"] for p in bus["inserts"][-1]["automation"][0]["points"]] == [0, 960, 1920, 2880]
        assert abs(db[0]) > 2 * abs(db[1])  # the loud moments stay close to the tone they had
        made[part] = db[1] - db[0]
    assert made["horns"] == pytest.approx(6, abs=0.1) and made["horns"] > made["pad"] > made["winds"]


def test_a_fader_curve_moves_by_section():
    step = [{"tick": 0, "value": -3.0, "step": True}, {"tick": 400, "value": 0.0, "step": True}]
    assert assemble._shifted_curve(step, [0, 400, 800], [0.0, -2.0, 0.0]) == [
        {"tick": 0, "value": -3.0, "step": True}, {"tick": 400, "value": -2.0, "step": True}, {"tick": 800, "value": 0.0, "step": True}]
    swell = [{"tick": 0, "value": 0.0}, {"tick": 800, "value": 8.0}]
    moved = assemble._shifted_curve(swell, [0, 400], [0.0, -3.0])
    assert [p["tick"] for p in moved] == [0, 399, 400, 800] and [p["value"] for p in moved] == [0.0, 3.99, 1.0, 5.0]
    assert assemble._shifted_curve([], [0, 400], [-1.0, 0.0]) == [{"tick": 0, "value": -1.0, "step": True}, {"tick": 400, "value": 0.0, "step": True}]


def test_a_part_that_stands_apart_is_eased_back_where_it_does(studio, tmp_path, monkeypatch):
    project, _ = assemble.build(tmp_path / "song", dict(WISHES), balance=False)
    song = copy.deepcopy(project.song)
    score = compose.write(song["composition"]["spec"])
    clock = assemble.Timeline(song)
    a, b = (clock.sample(clock.tick(score.sections[1].start + 1 + n)) for n in (0, score.sections[1].bars))
    noise = np.random.default_rng(1)

    def heard(project, short, stems):
        made = {n: noise.standard_normal((clock.sample(song["length_ticks"]), 2)) * 0.01 for n in ("pad-bus", "lead-bus", "bass-bus")}
        made["pad-bus"][a:b] *= 4  # far above the others in one section only
        return made
    monkeypatch.setattr(assemble, "_listen", heard)
    faders = {n["id"]: n for n in song["buses"]}
    before = {n: copy.deepcopy(f.get("gain_automation")) for n, f in faders.items()}
    assemble._weave(project, song, score)
    assert before["lead-bus"] == faders["lead-bus"].get("gain_automation") and before["bass-bus"] == faders["bass-bus"].get("gain_automation")
    old, new = ({p["tick"]: p["value"] for p in c} for c in (before["pad-bus"], faders["pad-bus"]["gain_automation"]))
    span = range(clock.tick(score.sections[1].start + 1), clock.tick(score.sections[2].start + 1))
    assert {round(new[t] - old[t], 1) for t in old} == {0.0, -assemble.EASED} and all((new[t] < old[t]) == (t in span) for t in old)


def test_how_far_a_part_stands_apart_is_measured_in_company():
    noise = np.random.default_rng(2)
    a, b, c = (noise.standard_normal((RATE * 4, 2)) * 0.02 for _ in range(3))
    alike = meter.apart({"a": a, "b": b, "c": c})
    assert all(-4 < s["usual"] < -2 for s in alike.values())
    assert 5 < meter.apart({"a": a * 3, "b": b, "c": c})["a"]["usual"] < 8
    assert meter.apart({"a": a, "b": b}) == {}  # two players may take turns


def test_weaving_in_never_loses_the_melody(monkeypatch):
    from types import SimpleNamespace as Fake
    song = edit.new_song("x", bpm=120, bars=8)
    song["buses"] = [{"id": f"{p}-bus", "gain_db": 0} for p in ("lead", "pad", "keys")] + [{"id": "master", "gain_db": 0}]
    score = Fake(base={"keys": "chords"}, sections=[Fake(start=0, bars=4), Fake(start=4, bars=4)])
    noise, rate = np.random.default_rng(5), song["sample_rate"]
    pad, high, keys = (noise.standard_normal((16 * rate, 2)).astype(np.float32) * 0.02 for _ in range(3))
    loud = np.where(np.arange(16 * rate) < 8 * rate, 1.0, 3.0)[:, None].astype(np.float32)

    def eased(drums: float) -> list[float]:
        monkeypatch.setattr(assemble, "_listen", lambda *a, **k: {"lead-bus": high * loud, "pad-bus": pad, "snare-bus": pad[::-1] * drums, "keys-bus": keys})
        for bus in song["buses"]:
            bus.pop("gain_automation", None)
        assemble._weave(None, song, score)
        return [p["value"] for p in song["buses"][0].get("gain_automation", [])]
    assert eased(0.0) == [0.0, -assemble.EASED]  # far above everything: eased in the second half only
    assert eased(12.0) == []  # the drums already cover it, so it stays where it is


def test_when_one_part_steps_back_the_next_is_measured_again(monkeypatch):
    """Easing a loud guitar left the zither standing alone in its place."""
    from types import SimpleNamespace as Fake
    song = edit.new_song("x", bpm=120, bars=4)
    noise, rate, level = np.random.default_rng(6), song["sample_rate"], {"lead": 1.6, "keys": 2.0, "pad": 0.6, "bass": 0.5}
    song["buses"] = [{"id": f"{p}-bus", "gain_db": 0} for p in (*level, "master")]
    heard = {f"{p}-bus": noise.standard_normal((8 * rate, 2)).astype(np.float32) * 0.02 * v for p, v in level.items()}
    monkeypatch.setattr(assemble, "_listen", lambda *a, **k: heard)
    assemble._weave(None, song, Fake(base={"keys": "chords"}, sections=[Fake(start=0, bars=4)]))
    gain = {b["id"]: b.get("gain_automation", [{"value": 0}])[0]["value"] for b in song["buses"]}
    after = meter.apart({p: x * 10 ** (gain[p] / 20) for p, x in heard.items()}, rate)
    assert max(s["most"] for s in after.values()) <= assemble.APART + 0.6, (gain, after)


def test_held_strings_sit_far_back_and_others_stay_close():
    """A listener: more of the room and less of the player makes sampled strings sound natural, because their attack is gone."""
    def named(name, synth="Recorded strings"):
        return sounds.bowed({"name": name, "synth": synth})
    assert all(named(n) for n in ("Cellos", "Violas", "Violins", "Violins, tremolo", "Double bass, bowed"))
    assert not any(named(n) for n in ("Cellos, plucked", "Violins, short")) and not named("Warm Ensemble", "OB-Xf")
    assert production.DISTANT["mix"] > 0.6


def test_a_steel_guitar_with_the_tune_plays_softly_through_a_spring(monkeypatch):
    """A listener: too close, too sharp, and the room around it did not work. It needs a spring reverb, and 5 dB less."""
    monkeypatch.setattr(edit, "airwindows_spec", lambda project, effect, settings: {"effect": effect, **settings})
    monkeypatch.setattr(edit, "plugin_spec", lambda project, name, parameters: {"effect": name, "parameters": parameters})
    chain = production.spring(SimpleNamespace(song={"sample_rate": RATE}), "lead-1")
    assert [i["id"].rpartition("-")[2] for i in chain] == ["tube", "ease", "tone", "speaker", "spring"]
    assert chain[-1]["effect"] == "Surge XT Effects" and production.eq_db(chain[2]["high"]) < -8
    assert sounds.steel({"name": "Archtop guitar", "recorded": "x"}) and not sounds.steel({"name": "Guitar banjo", "recorded": "x"})
    pattern = {"notes": [{"velocity": 100}, {"velocity": 1}]}
    assemble._pick_softly(pattern)
    assert [n["velocity"] for n in pattern["notes"]] == [75, 1] and assemble.STEEL_BACK == 5


def test_a_driving_bass_leads_with_the_layer_that_can_be_heard():
    """A listener: "sub is fine, but I can't hear it"."""
    score = compose.write(compose.complete({"template": "cyberpunk", "seed": 3}))
    shape = assemble.bass_shape(score, {})
    assert shape == "split" and assemble._sub_layer(score, shape) == 1
    assert not assemble._deep(score) and "engine-bass" in production.ROLES  # nothing cuts its body away
    layers = [{"name": "tone"}, {"name": "sub"}]
    assert assemble._drop(layers, 0, 1) < assemble._drop(layers, 1, 1)


def test_a_breakbeat_is_sampled_from_the_songs_own_kit(studio, tmp_path):
    from cli_daw import breaks, revise
    from cli_daw.wavefile import decode
    project, _ = assemble.build(tmp_path / "song", {**WISHES, "groove": "breakbeat", "bpm": 125})

    def sample():
        song = project.song
        track = next(t for t in song["tracks"] if t["id"] == "break-1")
        assert {c["asset"] for c in track["clips"]} == {k for k in song["assets"]}  # nothing is left over
        clips = sorted((c["start_tick"], c["frames"]) for c in track["clips"])
        ticks = 960 * song["tempo_map"][0]["bpm"] / 60 / song["sample_rate"]
        assert clips and all(a + n * ticks <= b + 1 for (a, n), (b, _) in zip(clips, clips[1:]))  # and none lies on another
        for a in song["assets"].values():
            audio = decode((project.root / a["file"]).read_bytes()).samples
            assert a["origin"]["category"] == "generated" and 0.01 < abs(audio).max() < 1
        return {k: a["sha256"] for k, a in song["assets"].items()}
    first = sample()
    done = bounce.run(project, stems=True, sample_format="float32")
    assert done["stem_residual_dbfs"] < -100
    gain = next(b["gain_db"] for b in project.song["buses"] if b["id"] == "break-bus")
    kick = next(b["gain_db"] for b in project.song["buses"] if b["id"] == "kick-bus")
    revise.run(project, "softer break")
    project = Project.open(project.root)
    after = {b["id"]: b["gain_db"] for b in project.song["buses"]}
    assert after[f"{breaks.PART}-bus"] < gain and after["kick-bus"] == pytest.approx(kick, abs=0.6)
    assemble.vary(project, "drums", 9)
    project = Project.open(project.root)
    assert sample() and first
    assert next(b["gain_db"] for b in project.song["buses"] if b["id"] == "break-bus") == after["break-bus"]  # what was asked for stays
