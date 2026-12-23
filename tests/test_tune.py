"""What a song says, and whether its melody says it: one idea, phrases, tension and release."""

import pytest

from cli_daw import assemble, brief, intent, tune
from cli_daw.compose import complete, write
from cli_daw.theory import chord_scale


def song(template="trip-hop", seed=1, **more):
    return write(complete({"template": template, "seed": seed, "minutes": 1.5, "band": "layered", **more}))


SONGS = [(t, s) for t in ("trip-hop", "synthwave", "ambient") for s in range(300, 312)]


def way(a, b):
    return (b > a) - (b < a)


def test_the_idea_keeps_its_line_and_comes_back():
    for template, seed in SONGS:
        s = song(template, seed)
        told = [h for h in s.history if h["change"] in ("statement", "sequence")]
        assert len(told) >= 2, (template, seed)
        for h in told:
            section = next(x for x in s.sections if x.id == h["section"])
            begin = (h["bar"] - 1 - section.start) * s.meter.steps
            idea = s.motifs.get(section.harmony, s.motif)
            sung = {n.step - begin: n.pitch for n in s.parts["lead"][section.id]}
            line = [(sung[a], d) for a, _, d in idea[:-1] if a in sung]
            assert len(line) == len(idea) - 1, (template, seed, h)
            assert all(way(p, q) == way(c, d) for (p, c), (q, d) in zip(line, line[1:])), (template, seed, h)


def test_the_tune_is_heard_before_the_peak():
    for template, seed in SONGS:
        s = song(template, seed)
        peak = next(i for i, x in enumerate(s.sections) if x.kind == "peak")
        assert any(h["section"] == x.id for x in s.sections[:peak] for h in s.history), (template, seed)


def test_ideas_are_short_and_can_be_sung():
    for template, seed in SONGS:
        idea = song(template, seed).motif
        assert 3 <= len(idea) <= 6 and idea[-1][1] >= 4  # lands on a held note
        assert max(d for *_, d in idea) - min(d for *_, d in idea) <= 6


def test_the_mood_shapes_the_idea():
    def drift(mood):
        lines = [[d for *_, d in song(seed=s, mood=[mood]).motif] for s in range(30)]
        return sum(line[-1] - max(line) for line in lines) / 30
    assert drift("melancholic") < drift("hopeful") - 0.4


def test_the_music_holds_still_and_then_something_falls_into_the_peak():
    turned = 0
    for template, seed in SONGS:
        s = song(template, seed, chords="loop")
        if not s.turn:
            continue
        turned += 1
        at = next(i for i, x in enumerate(s.sections) if x.id == s.turn.section)
        section, peak, steps = s.sections[at], s.sections[at + 1], s.meter.steps
        assert len({section.chord(b)[0].name for b in range(s.turn.hold, section.bars - s.raised)}) == 1
        late = [n for n in s.parts["lead"].get(section.id, []) if n.step >= s.turn.hold * steps]
        assert not any(n.step >= s.turn.hold * steps for p in ("snare", "counter") for n in s.parts.get(p, {}).get(section.id, []))
        if late:
            assert min(n.step for n in late) >= s.turn.falls * steps
            pitches = [n.pitch for n in sorted(late, key=lambda n: n.step)]
            assert pitches == sorted(pitches, reverse=True) and len(set(pitches)) == len(pitches)
            assert 1 <= abs(pitches[-1] - s.parts["lead"][peak.id][0].pitch) <= 3  # steps into the peak
    assert turned >= len(SONGS) * 0.7


def test_a_phrase_can_lean_and_let_go():
    leans = 0
    for template, seed in SONGS:
        s = song(template, seed)
        for x in s.sections:
            notes = s.parts["lead"].get(x.id, [])
            for a, b in zip(notes, notes[1:]):
                chord, _ = x.chord(a.step / s.meter.steps)
                if a.accent == 1.0 and a.length == 3 and a.pitch % 12 not in chord.tones and a.step % s.meter.steps == 0 and b.step == a.step + 3:
                    leans += b.pitch % 12 in chord.tones and 1 <= a.pitch - b.pitch <= 2 and a.pitch % 12 in chord_scale(chord, s.key)
    assert leans >= 20


@pytest.mark.parametrize("words,purpose", [("ambient background for studying", "background"), ("synthwave to dance to", "dance"),
                                           ("sad trip-hop", "listen"), ("dark synthwave game loop", "background")])
def test_the_words_say_what_the_music_is_for(words, purpose):
    assert complete({"seed": 3, **brief.read(words)[0]})["purpose"] == purpose


def test_background_music_stays_out_of_the_way():
    for template, seed in SONGS[::3]:
        near, far = (song(template, seed, purpose=p) for p in ("listen", "background"))
        count = [sum(len(n) for n in s.parts.get("lead", {}).values()) for s in (near, far)]
        assert far.turn is None and count[1] < count[0]


def test_the_plan_says_what_the_song_means():
    said = assemble.plan_of(song(mood=["melancholic"]), {})["intent"]
    assert said["says"] == intent.MEANINGS["melancholic"][0] and said["for"] == "listen"
    assert said["path"][0]["does"] == "opens the space" and said["turn"]["breaks_in_bar"] > said["turn"]["holds_from_bar"]


def test_gestures_have_a_line_for_every_rhythm():
    for lines in tune.GESTURES.values():
        for size, choices in lines.items():
            assert all(len(line) == size and line[0] == 0 for line in choices)
        assert set(lines) == {3, 4, 5}
