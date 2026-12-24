"""Every voice is a line of its own, and every line has players who can play it."""

import json
from pathlib import Path

import pytest

from cli_daw import assemble, compose, orchestra, players, sounds, voices
from cli_daw.theory import parse_chord


def song(template="ambient", seed=1, **wishes):
    return compose.write(compose.complete({"template": template, "seed": seed, **wishes}))


def walked(*names, **more):
    chords = [parse_chord(n) for n in names]
    return chords, voices.lead(chords, **more)


def test_voices_never_run_in_parallel_cross_or_leap():
    for template in ("ambient", "synthwave", "trip-hop"):
        for seed in range(12):
            s = song(template, seed, **({"chords": "romantic"} if seed % 2 else {}))
            line = [(c, v) for x in s.sections for (_, _, c), v in zip(x.chords, x.voicings)]
            assert voices.faults([c for c, _ in line], [v for _, v in line]) == [], (template, seed)
            assert all(len(v) == voices.COUNT for _, v in line)


def test_the_checker_finds_the_classic_faults():
    chords = [parse_chord("C"), parse_chord("D")]
    assert "parallel from C to D" in voices.faults(chords, [[48, 55, 64, 72], [50, 57, 66, 74]])
    assert "a leap from C to D" in voices.faults(chords, [[48, 55, 64, 72], [50, 57, 62, 81]])
    assert "crossed voices in D" in voices.faults(chords, [[48, 55, 64, 72], [50, 66, 62, 74]])


def test_active_notes_go_where_they_lean():
    for close in ("C", "Cm"):
        a, b = walked("Dm7" if close == "C" else "Fm", "G7", close)[1][1:]
        moves = {x % 12: y % 12 for x, y in zip(a, b)}
        assert moves[11] == 0 and moves[5] == (4 if close == "C" else 3)
    _, (a, b) = walked("C", "E")  # far apart as keys, close as lines
    assert sum(abs(x - y) for x, y in zip(a, b)) <= 5


def test_a_held_note_was_there_before_and_gives_way_by_step():
    leans = 0
    for seed in range(16):
        s = song("ambient", seed, band="drift", chords="romantic")
        for section in s.sections:
            notes = s.parts["pad"].get(section.id, [])
            for mark in (m for m in s.strokes if m["section"] == section.id and m["change"] == "held over"):
                at = (mark["bar"] - section.start - 1) * s.meter.steps
                line = sorted((n for n in notes if n.voice == mark["voice"]), key=lambda n: n.step)
                held = next((n for n in line if n.step < at < n.step + n.length), None)
                if held is None:
                    continue  # the part had not entered yet
                after = next(n for n in line if n.step == held.step + held.length)
                chord, _ = section.chord(at / s.meter.steps)
                pitch = held.pitch - section.shift
                assert pitch % 12 not in chord_tones(s, section, at) and 1 <= held.pitch - after.pitch <= 2
                leans += 1
    assert leans > 20


def chord_tones(s, section, at):
    chord, _ = section.chord(at / s.meter.steps)
    return {(t - section.shift) % 12 for t in chord.tones}


def test_a_romantic_song_is_led_astray_once_and_comes_home():
    astray = 0
    for seed in range(20):
        s = song("synthwave", seed, chords="romantic", key_change=False)
        ends = [[c.root for _, _, c in x.chords][-2:] for x in s.sections]
        tonic = s.key.tonic
        assert ends[-1][-1] == tonic
        assert not any(e == [(tonic + 7) % 12, tonic] for e, x in zip(ends[:-1], s.sections) if x.kind != "peak"), "an early ending"
        wrong = [e for e in ends if e == [(tonic + 7) % 12, (tonic + (8 if s.key.dark else 9)) % 12]]
        assert len(wrong) <= 1
        astray += len(wrong)
    assert astray > 10


@pytest.mark.parametrize("template,mood", [("synthwave", ["tense"]), ("ambient", ["serene"])])
def test_an_orchestra_passes_the_tune_around(template, mood):
    for seed in range(6):
        s = song(template, seed, band="orchestra", mood=mood, drums=True, minutes=1.75, purpose="listen")
        told = orchestra.tellers(s)
        assert len({n for names in told.values() for n in names}) >= 3
        first = next(s_.id for s_ in s.sections if s_.id in told)
        peak = next(s_.id for s_ in s.sections if s_.kind == "peak")
        assert len(told[first]) == 1 < len(told[peak]) or first == peak
        assert not players.stiffness(s, assemble.patterns(s))


def test_every_seat_can_play_its_line():
    """The recorded instruments as measured, without needing the files."""
    ranges = {s["name"]: (min(s["keys"]), max(s["keys"])) for s in json.loads((Path(orchestra.__file__).parent / "packs/measured.json").read_text(encoding="utf-8"))["sounds"].values() if "keys" in s}
    ranges |= {"Cellos": (36, 77), "Violas": (48, 86), "Violins": (55, 86), "French horn": (33, 77), "French horn, muted": (46, 77), "Trombone": (34, 65), "Clarinet": (50, 90),
              "Flute": (60, 96), "Bassoon": (34, 75), "Cellos, short": (36, 77), "Violins, short": (55, 86), "Concert harp": (28, 102),
              "Double bass, bowed": (24, 60), "Tuba": (29, 62), "Violins, tremolo": (55, 86), "Trumpet, muted": (58, 84)}
    m = {"lufs": -20, "peak": -9, "attack_ms": 60, "bands": [-9, -9, -9, -20, -30], "width": -9, "sustain": -3, "release": -20, "velocity": 9, "tuned": 1}
    library = {"sounds": {f"{i:064x}": {"synth": "Recorded", "name": n, "roles": ["lead"], "tags": ["recorded"], "recorded": n, "license": "CC0",
                                       "keys": list(range(a, b + 1)), "measured": {"lead": m}, "problems": {}} for i, (n, (a, b)) in enumerate(ranges.items())}}
    for seed in range(8):
        for template in ("synthwave", "ambient"):
            s = song(template, seed, band="orchestra", sounds={"recorded": "all"}, mood=["tense"] if seed % 2 else ["serene"])
            s.parts = {p: v for p, v in s.parts.items() if p not in ("kick", "snare", "timpani")}
            chosen = orchestra.cast(s, library)
            assert set(chosen) == set(s.parts)
            for part in ("pad", "lead", "horns"):
                wanted = {r["name"] for r in orchestra.seats(s)[part] if any(x.energy >= r["floor"] for x in s.sections if x.id in s.parts.get(part, {}))}
                assert wanted == {c["name"] for c in chosen.get(part, [])}, (seed, template, part)


def preset(tags):
    return {"synth": "TyrellN6", "name": "x", "tags": tags, "file": "none"}


def test_mono_synths_are_never_given_a_chord():
    assert sounds.mono(preset(["mono"])) and not sounds.mono(preset(["poly"])) and sounds.mono(preset([]))
    assert not sounds.mono({**preset([]), "recorded": "piano"})
    s = song("trip-hop", 3, band="trio")
    for part in ("lead", "keys"):
        for notes in s.parts[part].values():
            single = orchestra.heard(notes, "-line")
            assert all(a.step + a.length <= b.step for a, b in zip(single, single[1:]))
            assert {n.step for n in single} == {n.step for n in notes}
    chosen = {"pad": [preset(["poly"]), preset(["mono"])]}
    orchestra.lines_for_mono(chosen, {}, assemble.PANS, assemble.LAYER_DROP)
    assert [c["seat"]["voices"] for c in chosen["pad"]] == [None, (0,), (1,), (2,), (3,)]  # recorded once for each voice
    for section, notes in s.parts["pad"].items():
        for v in range(4):
            line = sorted(orchestra.heard(notes, f"-v{v}"), key=lambda n: n.step)
            assert all(a.step + a.length <= b.step for a, b in zip(line, line[1:]))


def test_everybody_leans_into_the_end_of_a_phrase_and_recovers():
    s = song("ambient", 2, band="chamber")
    section = max(s.sections, key=lambda x: x.bars)
    late = [players.ease(s, section, section.bars - x) for x in (1, 0.75, 0.5, 0.25)]
    assert late == sorted(late) and late[0] == 0 < late[-1] and players.ease(s, section, 0) == 0
    assert players.ease(song("synthwave", 2, band="machines"), section, section.bars - 0.25) == 0
