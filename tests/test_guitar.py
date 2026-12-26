"""The folk guitarist: shapes a hand can hold, strokes that cross the strings, and strings that ring."""

import itertools
import json
import statistics

import numpy as np
import pytest

from cli_daw import assemble, audition, brief, guitar, perform, players, recorded, scenes, sounds
from cli_daw.compose import STEP, base_of, complete, write
from cli_daw.recorded.sfz import regions
from cli_daw.theory import QUALITIES, Chord, chord_at, parse_key

MS = 960 / 60_000


def song(style="strum", seed=1, **more):
    return write(complete({"template": "folk", "guitar": style, "seed": seed, "minutes": 1.5, **more}))


def named(name, capo=0):
    key = parse_key("C major")
    root = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}[name[0]]
    shape = guitar.shapes(*guitar._asked(chord_at(key, root, name[1:])), capo)[0][1]
    return "".join("x" if f is None else str(f) for f in shape.frets)


def test_common_chords_are_held_as_people_hold_them():
    assert {n: named(n) for n in ("C", "D", "E", "F", "G", "A", "Em", "Am", "Dm")} == {
        "C": "x32010", "D": "xx0232", "E": "022100", "F": "133211", "G": "320003", "A": "x02220", "Em": "022000", "Am": "x02210", "Dm": "xx0231"}


def test_every_chord_fits_a_hand():
    for root, quality in itertools.product(range(12), QUALITIES):
        chord = Chord(root, quality, "")
        found = guitar.shapes(*guitar._asked(chord), 0)
        assert found, (root, quality)
        for _, shape in found:
            held = [f for f in shape.frets if f]
            assert guitar.fingers(shape.frets) <= 4 and (not held or max(held) - min(held) <= guitar.REACH)
            assert {p % 12 for p in shape.pitches.values()} <= set(chord.tones)


def test_a_capo_makes_strings_ring():
    chords = [Chord(r, "", "") for r in (8, 1, 3)]  # A flat, D flat and E flat
    capo = guitar.capo_for(chords)
    ringing = [sum(guitar.shapes(*guitar._asked(c), at)[0][1].frets.count(0) for c in chords) for at in (0, capo)]
    assert capo and ringing[1] >= ringing[0] + 3


def strokes(score, section, way):
    """The notes of each stroke in the order they sound, with the time between the first and the last in ms."""
    written = {}
    for n in score.parts["keys"][section.id]:
        if n.stroke == way:
            written.setdefault(n.step, set()).add(n.pitch)
    heard = perform.play(score, "keys", section)
    for step, pitches in written.items():
        near = sorted((n for n in heard if n["pitch"] in pitches and abs(n["tick"] - step * STEP) < STEP * 0.9), key=lambda n: n["tick"])
        if len(near) == len(pitches) > 2:
            yield [n["pitch"] for n in near], (near[-1]["tick"] - near[0]["tick"]) / MS / score.spec["bpm"]


def test_a_strum_crosses_the_strings():
    score = song("strum", meter="4/4")
    down, up = ([x for s in score.sections for x in strokes(score, s, way)] for way in (1, -1))
    assert len(down) > 10 and len(up) > 5
    assert all(p == sorted(p) for p, _ in down) and all(p == sorted(p, reverse=True) for p, _ in up)
    assert all(6 < ms < 60 for _, ms in down + up)
    assert statistics.mean(len(p) for p, _ in down) > statistics.mean(len(p) for p, _ in up) + 0.5  # the way up catches fewer strings


def test_slow_strokes_let_every_string_be_heard():
    score = song("wide", meter="4/4", seed=3)
    slow = [ms for s in score.sections for _, ms in strokes(score, s, guitar.SLOW)]
    assert slow and min(slow) > 50


@pytest.mark.parametrize("style", ["strum", "pick", "wide"])
def test_no_more_notes_than_strings_and_none_outlives_its_finger(style):
    score = song(style, seed=4)
    at, steps = guitar.neck(score), score.meter.steps
    for section in score.sections:
        notes = [n for n in score.parts["keys"].get(section.id, []) if n.pitch not in guitar.MUTED]
        for moment in {n.step for n in notes}:
            assert len({n.pitch for n in notes if n.step <= moment < n.step + n.length}) <= 6
        for (bar, _, _), after in zip(section.chords, section.chords[1:]):
            held = {p + section.shift for p in at[section.id, after[0]].pitches.values()}
            change = after[0] * steps
            assert all(n.pitch in held for n in notes if n.step < change < n.step + n.length), (section.id, bar)


def test_the_hand_keeps_a_pattern_and_changes_it_where_phrases_end():
    for style, seed in itertools.product(("strum", "pick", "wide"), (1, 2, 3)):
        score = song(style, seed, meter="4/4")
        steps, same, turned = score.meter.steps, [], []
        for section in (s for s in score.sections if s.bars >= 8):
            bars = [frozenset(n.step - b * steps for n in score.parts["keys"].get(section.id, []) if b * steps <= n.step < (b + 1) * steps) for b in range(section.bars)]
            for b in range(0, section.bars - 3, 4):
                same.append(len(bars[b] & bars[b + 1]) / max(1, len(bars[b] | bars[b + 1])))
                turned.append(bars[b + 2] != bars[b + 3])
        assert statistics.mean(same) > 0.5 and statistics.mean(turned) >= 0.5, (style, seed)


def test_the_thumb_moves_between_two_strings():
    score = song("pick", meter="4/4", seed=2)
    section = max(score.sections, key=lambda s: s.bars)
    steps, low = score.meter.steps, []
    for bar in range(section.bars):
        here = [n for n in score.parts["keys"][section.id] if bar * steps <= n.step < (bar + 1) * steps]
        low.append(len({n.pitch for n in here if n.pitch < 57}))
    assert statistics.mean(low) >= 1.4


def test_the_three_ways_are_three_kinds_of_music():
    def onsets(style):
        score = song(style, 2, meter="4/4", shape="journey")
        notes = [n for v in score.parts["keys"].values() for n in v]
        return score, len({(id(v), n.step) for v in score.parts["keys"].values() for n in v}) / score.bars, sum(n.stroke != 0 for n in notes) / len(notes)
    (strum, busy, struck), (pick, _, picked), (wide, sparse, _) = map(onsets, ("strum", "pick", "wide"))
    assert struck > 0.6 and picked < 0.2 and busy > 1.3 * sparse
    assert "kick" in strum.parts and "kick" not in pick.parts
    assert strum.spec["bpm"] > wide.spec["bpm"]


def test_folk_songs_stand_on_plain_chords():
    names = [c for seed in range(1, 13) for s in song("pick", seed).sections for _, _, c in s.chords]
    assert sum(c.quality in ("", "m") for c in names) > 0.7 * len(names) and not {"maj9", "m9", "69"} & {c.quality for c in names}


def test_nothing_sounds_programmed():
    for style, meter in (("strum", "4/4"), ("strum", "6/8"), ("pick", "3/4"), ("wide", "4/4"), ("strum", "7/8"), ("lyre", "4/4"), ("lyre", "6/8")):
        for seed in (1, 2, 3):
            score = song(style, seed, meter=meter)
            made = {f"{s.id}-{p}": {"notes": perform.play(score, p, s)} for p, v in score.parts.items() for s in score.sections if s.id in v}
            assert players.stiffness(score, made) == [], (style, meter, seed)


def test_muted_strokes_stay_on_their_keys_when_the_song_moves_up():
    score = song("strum", 3, meter="4/4", key_change=True, shape="verse-chorus")
    pitches = {n.pitch for v in score.parts["keys"].values() for n in v}
    assert any(s.shift for s in score.sections) and {p for p in pitches if p < 36} <= set(guitar.MUTED)


def test_plain_words_find_the_guitar():
    assert brief.read("a quiet campfire")[0]["guitar"] == "pick" and brief.read("a jig")[0]["meter"] == "6/8"
    for text, style in (("a medieval tavern", "strum"), ("a talk by the campfire", "pick"), ("a wild west town", "wide")):
        cue = scenes.read(text)[0][0]
        assert (cue["band"], cue["guitar"]) == ("folk", style), text


def test_our_maps_play_what_was_reviewed():
    maps = [(s, i) for s in recorded.pack()["sources"] for i in s["instruments"] if "map" in i]
    assert len(maps) == 12
    for source, instrument in maps:
        found = [r for i in source["instruments"] if "map" in i for r in regions(recorded.Path(recorded.__file__).parent / "maps" / i["map"])]
        assert {r["sample"] for r in found} == {f[0] for f in source["files"] if f[0].endswith((".wav", ".flac")) and f[0].split("/")[1] not in ("up", "down") and "zither_c7" not in f[0]}, instrument["name"]


def test_the_lyre_rings_on_open_strings_over_one_drone():
    for seed in range(1, 6):
        score = song("lyre", seed, meter="4/4")
        strings = guitar.tuned(score.key)
        assert len(strings) == 10 and strings[0] >= 60 and strings[-1] <= 86
        base = {p - s.shift for s in score.sections for n in score.parts["keys"].get(s.id, []) for p in [n.pitch]}
        assert base <= set(strings), "a lyre has no frets"
        assert {(n.pitch - s.shift - score.key.tonic) % 12 for s in score.sections for n in score.parts["pad"].get(s.id, [])} == {0}
        low = [n.pitch for v in score.parts["bass"].values() for n in v]
        assert min(low) >= 28 and max(low) <= 55


def test_old_rites_have_no_guitar():
    for text in ("a pagan ritual in the forest", "a viking village at night", "tribal music with bagpipes"):
        cue = scenes.read(text)[0][0]
        assert (cue["scene"], cue["guitar"]) == ("rite", "lyre"), text
        assert base_of(complete({"seed": 3, **{k: v for k, v in cue.items() if k != "scene"}}))["cast"]["keys"] == ["Medieval lyre"]


def test_every_style_is_played_by_its_own_people():
    library = sounds.cc0({**json.loads((recorded.Path(recorded.__file__).parents[1] / "packs/measured.json").read_text(encoding="utf-8"))})
    for style in guitar.STYLES:
        for seed in range(1, 13):
            score = write(complete({"template": "folk", "band": "folk", "guitar": style, "seed": seed, "minutes": 1.3}))
            chosen = assemble.choose_sounds(score, library)
            assert assemble._strangers(score, chosen) == [], (style, seed)
            assert style != "lyre" or min(n.pitch for v in score.parts.get("lead", {}).values() for n in v) >= guitar.PIPE[0]
            assert chosen["keys"][0]["name"] in guitar.STYLES[style]["cast"]["keys"] and chosen["keys"][0]["shift"] == 0, (style, seed)


def test_a_stand_in_is_reported():
    score = song("strum", 3)
    assert any("Archtop guitar" in w and "Piano" in w for w in assemble._strangers(score, {"keys": [{"name": "Piano"}]}))


def test_a_flat_or_misplaced_instrument_is_found():
    """A zither that was 27 cents flat and two octaves too high passed every check, and a listener heard it at once."""
    t = np.arange(48000) / 48000

    def plucked(key, cents):
        hz = 440 * 2 ** ((key - 69 + cents / 100) / 12)
        return np.stack([sum(np.sin(2 * np.pi * hz * k * t) / k for k in (1, 2, 3)) * np.exp(-2 * t)] * 2, 1)
    assert sounds.off_pitch(plucked(67, 0), 67) == (0, 0)
    assert abs(sounds.off_pitch(plucked(67, -27), 67)[0] + 27) <= 1
    assert sounds.off_pitch(plucked(84, 0), 60)[1] == 2
    fine = {"after": -90, "levels": [-20] * 3, "forces": [-30, -25, -20]}
    assert audition.problem("keys", {**fine, "cents": [2, -40, 1], "octaves": [0, 1, 0]}, real=True) is None  # one string may stray
    assert "flat" in audition.problem("keys", {**fine, "cents": [-24, -29, -26], "octaves": [0, 0, 0]}, real=True)
    assert "octaves" in audition.problem("keys", {**fine, "cents": [0, 0, 0], "octaves": [2, 2, 2]}, real=True)
