"""Cyberpunk: the rhythm moves and the harmony stays trapped. The rules of the style, checked on many songs."""
import json
from pathlib import Path

import pytest

from cli_daw import assemble, edit, machine, players, scenes, sounds
from cli_daw.compose import complete, write
from cli_daw.timeline import Timeline

LIBRARY = sounds.cc0(json.loads((Path(sounds.__file__).parent / "packs/measured.json").read_text(encoding="utf-8")))


def cue(seed=1, **more):
    return write(complete({"template": "cyberpunk", "seed": seed, "minutes": 2, **more}))


SONGS = [cue(seed) for seed in range(12)]


def test_no_cymbals_no_snare_and_a_current_that_never_stops():
    for s in SONGS:
        assert set(s.parts) <= {"pad", "texture", "bass", "keys", "lead", "kick"} and {"pad", "bass", "lead", "kick"} <= set(s.parts)
        for x in s.sections:
            assert {n.step for n in s.parts["pad"][x.id]} == {0} and all(n.length == x.bars * s.meter.steps for n in s.parts["pad"][x.id])


def test_the_harmony_is_trapped_and_the_root_can_always_be_told():
    for s in SONGS:
        assert {c.low for x in s.sections for _, _, c in x.chords} == {s.key.tonic}
        assert all(n.pitch % 12 == s.key.tonic and n.pitch < 53 for v in s.parts["bass"].values() for n in v)
        figure = {n.pitch % 12 for v in s.parts["lead"].values() for n in v}
        assert s.key.tonic in figure and len(figure) <= 3  # one color, and the fifth that ends a phrase
        assert all(p in s.key.scale for p in figure)


def test_the_figure_is_short_and_leaves_room_for_its_echoes():
    for s in SONGS:
        steps = [step for step, *_ in machine.figure(s)]
        around = [b - a for a, b in zip(steps, [*steps[1:], steps[0] + 32])]
        assert 3 <= len(steps) <= 4 and max(around) >= 8, steps


def test_only_the_peak_lifts_the_figure():
    for s in SONGS:
        top = {x.kind: max((n.pitch for n in s.parts["lead"].get(x.id, [])), default=0) for x in s.sections}
        assert top["peak"] > max(v for k, v in top.items() if k != "peak")


def test_the_threat_only_stands_on_the_key_note():
    seen = 0
    for seed in range(40):
        s = cue(seed, minutes=1.2)
        if players.cast(s.base, s.spec, "lead") == machine.THREAT:
            seen += 1
            assert s.key.mode == "phrygian" and {n.pitch % 12 for x in s.sections if x.kind == "verse" for n in s.parts["lead"].get(x.id, [])} <= {s.key.tonic, (s.key.tonic + 7) % 12}
    assert seen and machine.THREAT not in machine.settings({"key": "E minor"})["cast"]["lead"]


def test_the_kick_keeps_one_way_of_driving():
    ways = {machine.kick_of(s) for s in SONGS}
    assert len(ways) >= 2 and machine.kick_of(cue(1, bpm=134)) == "relentless"
    for s in SONGS:
        bars = {tuple(sorted(n.step % 16 for n in v if n.step // 16 == b)) for v in s.parts["kick"].values() for b in range(1, 3)} - {()}
        assert len(bars) == 1


@pytest.mark.parametrize("more", [{"shape": "seamless"}, {"minutes": 0.2}, {"meter": "7/8"}, {"chords": "loop"}, {"drums": False}, {"without": ["lead"]}, {"restraint": 0.85}])
def test_other_wishes_still_give_a_song(more):
    for seed in range(3):
        s = cue(seed, **more)
        assert s.parts["pad"] and s.parts["bass"] and ("kick" in s.parts) == more.get("drums", True) and ("lead" in s.parts) == ("without" not in more)
        assert not players.stiffness(s, assemble.patterns(s)) or more == {"minutes": 0.2}


def test_the_style_plays_its_own_sounds_and_nobody_else_gets_them():
    chosen = assemble.choose_sounds(SONGS[0], LIBRARY)
    names = {p: [x["name"] for x in v] for p, v in chosen.items()}
    assert names["pad"][0] == "Trapped Current" and names["bass"][0] in players.BANDS["cyberpunk"]["cast"]["bass"] and names["lead"][0] in players.BANDS["cyberpunk"]["cast"]["lead"]
    new = {"Trapped Current", *players.BANDS["cyberpunk"]["cast"]["bass"], "Hollow Machine Pluck", *players.BANDS["cyberpunk"]["cast"]["lead"]}
    assert not any(s["name"] in new for role in ("pad", "bass", "keys", "lead", "texture") for s in sounds.rank(LIBRARY, role))


def test_words_lead_to_the_style():
    for words in ("dark cyberpunk music", "a futuristic chase", "neon city at night", "a battle in a dystopian megacity"):
        assert scenes.read(words)[0][0]["band"] == "cyberpunk", words
    assert "band" not in scenes.read("victory in a cyberpunk game")[0][0] and scenes.read("a futuristic battle with an orchestra")[0][0]["band"] == "orchestra"
    assert scenes.read("a battle in the city")[0][0]["band"] == "machines"


def test_the_filters_open_the_echo_reaches_and_the_floor_leans(monkeypatch):
    monkeypatch.setattr(edit, "airwindows_spec", lambda project, effect, settings: {"effect": effect})
    for s in SONGS[:4]:
        song = edit.new_song("x", bpm=s.spec["bpm"], meter="4/4", bars=s.bars)
        song["buses"] = [*({"id": b, "inserts": [{"id": "strip"}]} for b in ("pad-bus", "bass-bus", "keys-bus", "lead-bus")), {"id": "echo"}, *song["buses"]]
        machine.move(None, song, s)
        buses, clock = {b["id"]: b for b in song["buses"]}, Timeline(song)
        points = buses["lead-bus"]["inserts"][-1]["automation"][0]["points"]
        at = {x.kind: next(p["value"] for p in points if p["tick"] == clock.tick(x.start + 1)) for x in s.sections}
        assert at["peak"] == max(at.values()) and at["outro"] < at["peak"] and [p["tick"] for p in points] == sorted({p["tick"] for p in points})
        assert max(p["value"] for p in buses["echo"]["gain_automation"]) == machine.THROW
        deep = {b: -min(p["value"] for p in buses[b]["gain_automation"]) for b in ("bass-bus", "pad-bus")}
        assert deep["bass-bus"] > deep["pad-bus"] >= 1.5
        silent = next(x for x in s.sections if x.id not in s.parts["kick"])  # the floor goes on breathing without a kick
        inside = [p["value"] for p in buses["bass-bus"]["gain_automation"] if clock.tick(silent.start + 1) <= p["tick"] < clock.tick(silent.start + 2)]
        assert min(inside) < -3
    assert set(s.base["echoes"]) == {"lead"}


def test_a_figure_slides_where_it_leaves_the_root_and_only_there():
    """A listener wanted notes that bend into each other, "like a guitarist sliding up a fretboard"."""
    from cli_daw import orchestra, song as songs
    slides = rubs = 0
    for seed in range(1, 26):
        score = cue(seed)
        rub = players.cast(score.base, score.spec, "lead") == machine.FRICTION
        for section in score.sections:
            written = score.parts["lead"].get(section.id)
            if not written:
                continue
            line = written if rub else orchestra.line(written)
            tied = players.slurs(line, section.character)
            for a, b in zip(line, line[1:]):
                over = a.length - (b.step - a.step)
                assert rub or over <= machine.SLIDE and a.slide in ((None, True) if over > 0 else (None,))
                if 0 < over <= machine.SLIDE and a.pitch != b.pitch:
                    assert a.step in tied
                    slides += 1
                if over > machine.SLIDE:
                    assert a.step not in tied
                    rubs += a.pitch != b.pitch
    assert slides and rubs
    notes = [{"tick": 0, "duration": 900, "pitch": 57, "channel": 1, "slur": True}, {"tick": 960, "duration": 960, "pitch": 64, "channel": 1}]
    assert songs._join(notes, 48)[0]["duration"] == 1008 and songs._join(notes, 0)[0]["duration"] == 960


def test_a_driving_bass_has_its_depth_in_the_center_and_moves_above_it():
    """A listener asked for "more low end like pultec style, octave down, and some flanger on the low mids part", and "a wink at the tb303"."""
    seen, slides = set(), 0
    for seed in range(12):
        for bpm in (96, 128):
            s = cue(seed, bpm=bpm)
            name, layers = players.cast(s.base, s.spec, "bass"), [x["name"] for x in assemble.choose_sounds(s, LIBRARY)["bass"]]
            assert machine.pushes(s) == (bpm == 128) == (name != machine.SWELL), "slower songs have the soft bass"
            assert layers[0] == name and (layers[1] == machine.SUB) == machine.pushes(s)
            root = min(n.pitch for v in s.parts["bass"].values() for n in v)
            assert root + machine.sub_shift(s) >= 24, "speakers would only shake"
            seen.add(name)
            for a, b in ((a, b) for v in s.parts["bass"].values() for a, b in zip(v, v[1:])):
                assert name == machine.SQUELCH or not a.slide
                slides += bool(a.slide)
                assert not a.slide or 0 < a.step + a.length - b.step <= machine.SLIDE
    assert machine.SQUELCH in seen and slides
    assert machine.sub_shift(cue(1, bpm=128, key="D phrygian")) == -12 and machine.sub_shift(cue(1, bpm=128, key="E phrygian")) == 0
