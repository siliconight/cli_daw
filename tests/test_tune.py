"""What a song says, and whether its melody says it: one idea, phrases, tension and release."""

import pytest

from cli_daw import assemble, brief, compose, intent, tune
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
        told = [h for h in s.history if h["change"] in tune.TOLD]
        assert len(told) >= 2, (template, seed)
        for h in told:
            section = next(x for x in s.sections if x.id == h["section"])
            begin = (h["bar"] - 1 - section.start) * s.meter.steps
            slow = 2 if h["change"] == "broad" else 1
            if slow == 2 and s.history[s.history.index(h) - 1]["change"] == "broad":
                continue  # the second half of the slow telling, already checked
            idea = [(a * slow, n, d) for a, n, d in s.idea(section)]
            sung = {n.step - begin: n.pitch for n in s.parts["lead"][section.id]}
            line = [(sung[a], d) for a, _, d in idea[:-1] if a in sung]
            assert len(line) == len(idea) - 1, (template, seed, h)
            assert all(way(p, q) == way(c, d) for (p, c), (q, d) in zip(line, line[1:])), (template, seed, h)


def test_the_tune_is_heard_before_the_peak():
    for template, seed in SONGS:
        s = song(template, seed)
        peak = next(i for i, x in enumerate(s.sections) if x.kind == "peak")
        assert any(h["section"] == x.id for x in s.sections[:peak] for h in s.history), (template, seed)


def test_a_tune_can_hold_still_while_the_chords_change():
    held = moved = 0
    for template, seed in SONGS:
        s = song(template, seed)
        for h in (h for h in s.history if h["change"] == "same"):
            section = next(x for x in s.sections if x.id == h["section"])
            begin, two = (h["bar"] - 1 - section.start) * s.meter.steps, 2 * s.meter.steps
            if s.turn and s.turn.section == section.id and begin + two > s.turn.hold * s.meter.steps:
                continue
            here = {n.step: n.pitch for n in s.parts["lead"][section.id]}
            notes = [k for k in here if begin - two <= k < begin]
            assert notes and all(here[k + two] == here[k] for k in notes if k + two in here)
            held += 1
            moved += any(section.chord(k / s.meter.steps)[0] != section.chord((k + two) / s.meter.steps)[0] for k in notes)
    assert held >= 8 and moved >= held * 0.6


def test_the_first_telling_stands_alone_and_the_song_opens_up_around_it():
    alone = 0
    for band in ("trio", "machines", "electric", "chamber", "drift"):
        for seed in range(300, 306):
            s = song("ambient" if band in ("chamber", "drift") else "trip-hop", seed, band=band, purpose="listen")
            first = next(x for x in s.sections if s.parts["lead"].get(x.id))
            bars = first.bars if first.theme == "hint" else 4
            if first.kind == "peak" or bars == 4 and first.theme != "hint" and first.bars < 8:
                continue
            until = bars * s.meter.steps
            playing = {p for p, v in s.parts.items() if any(n.step < until for n in v.get(first.id, []))}
            assert "lead" in playing and len(playing) <= 2, (band, seed, playing)
            alone += 1
    assert alone >= 20


def test_a_song_never_starts_with_silence():
    for band in ("trio", "machines", "electric", "chamber", "drift", "layered"):
        for seed in range(400, 410):
            s = song("ambient" if band in ("chamber", "drift") else "trip-hop", seed, band=band)
            opening = s.sections[0].id
            assert min(n.step for v in s.parts.values() for n in v.get(opening, [])) < s.meter.steps, (band, seed)


def test_a_bridge_argues_with_the_idea():
    s = song(shape="aaba", seed=4, minutes=3)
    bridge = next(x for x in s.sections if x.kind == "bridge")
    assert bridge.id in s.challenged and s.idea(bridge) != s.motif == s.idea(s.sections[1])


def test_the_sketch_is_the_same_song():
    s = song(band="machines", seed=305)
    bare = write(assemble.sketch_of(s.spec))
    assert set(bare.parts) <= {"lead", "keys", "snare"} and bare.motif == s.motif
    assert [c.name for x in bare.sections for *_, c in x.chords] == [c.name for x in s.sections for *_, c in x.chords]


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
        s = song(template, seed, restraint=0)  # all that was written, before the last step takes some of it away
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
    total = [0, 0]
    for template, seed in SONGS[::3]:
        near, far = (song(template, seed, purpose=p) for p in ("listen", "background"))
        count = [sum(len(n) for n in s.parts.get("lead", {}).values()) for s in (near, far)]
        assert far.turn is None and not any(h["change"] in ("broad", "glimpse") for h in far.history)
        total = [a + b for a, b in zip(total, count)]
    assert total[1] < 0.9 * total[0]


def test_the_plan_says_what_the_song_means():
    said = assemble.plan_of(song(mood=["melancholic"], chords="loop"), {})["intent"]
    assert said["says"] == intent.MEANINGS["melancholic"][0] and said["for"] == "listen"
    assert said["path"][0]["does"] == "opens the space" and said["turn"]["breaks_in_bar"] > said["turn"]["holds_from_bar"]


def test_gestures_have_a_line_for_every_rhythm():
    for lines in tune.GESTURES.values():
        for size, choices in lines.items():
            assert all(len(line) == size and line[0] == 0 for line in choices)
        assert set(lines) == {3, 4, 5}


def test_the_picture_opens_with_the_song():
    s = song(band="machines", shape="aaba", seed=4, minutes=3)
    parts = assemble._stretches(s)
    assert parts[0][0] == 0 and all(a[1] == b[0] for a, b in zip(parts, parts[1:])) and parts[-1][1] == s.bars
    peak = next(x for x in s.sections if x.kind == "peak")
    assert max(p[3] for p in parts) == 0 == next(p[3] for p in parts if p[0] == peak.start)
    held = next(p for p in parts if p[0] == next(x.start for x in s.sections if x.id == s.turn.section) + s.turn.hold)
    before = parts[parts.index(held) - 1]
    assert held[3] < before[3] - 3 and held[2] < before[2]


def test_eq_controls_read_back():
    from cli_daw import airwindows, production
    for db in (-9, -3, 0, 2, 8):
        assert abs(production.eq_db(production.eq_gain(db)) - db) < 0.05
    name, settings = production.eq((200, 0), (3500, 3), (9000, -2))
    assert airwindows.settings_of(airwindows.effect_state(name, settings))[1] == pytest.approx(settings["treble"], abs=1e-5)


def test_the_idea_goes_through_something_and_gets_home():
    seen = {k: 0 for k in ("broad", "urgent", "interrupted", "glimpse")}
    for template, band in (("synthwave", "orchestra"), ("trip-hop", "machines"), ("ambient", "chamber")):
        for seed in range(10):
            s = song(template, seed, band=band, mood=["tense"], purpose="listen", minutes=2.5)
            steps = s.meter.steps
            for i, h in enumerate(s.history):
                if h["change"] not in seen:
                    continue
                seen[h["change"]] += 1
                section = next(x for x in s.sections if x.id == h["section"])
                begin = (h["bar"] - 1 - section.start) * steps
                notes = [n for n in s.parts["lead"].get(section.id, []) if begin <= n.step < begin + 4 * steps]
                if h["change"] == "broad" and s.history[i - 1]["change"] != "broad":
                    starts = [n.step - begin for n in notes]
                    assert {2 * a for a, _, _ in s.idea(section)} <= set(starts), "the same rhythm, twice as slow"
                if h["change"] == "broad":
                    assert section.kind == "peak"
                if h["change"] in ("urgent", "interrupted"):
                    assert section.id in s.challenged
    assert all(n > 3 for n in seen.values()), seen


def test_the_strongest_draft_is_kept():
    call = [(0, 4, 0), (4, 4, 0), (8, 4, 4), (12, 4, 3), (16, 8, 2)]
    ladder = [(0, 4, 0), (4, 4, 1), (8, 4, 2), (12, 4, 3)]
    assert tune.strength(call) > 2 > tune.strength(ladder)
    spec = compose.complete({"template": "ambient", "seed": 4})
    ideas = [tune.write_motif({**spec, "seed": n}, compose.Meter(4, 4), 0.4) for n in range(60)]
    assert len({tuple(i) for i in ideas}) > 50 and min(map(tune.strength, ideas)) > 1.2
