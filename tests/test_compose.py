"""The composer: form, harmony, melody, rhythm, performance, seeds and originality."""

import copy

import pytest

from cli_daw import assemble, breaks, brief, compose, originality, perform, players, voices
from cli_daw.compose import STEP, chance, complete, write, write_harmony
from cli_daw.errors import DawError
from cli_daw.theory import chord_scale, parse_chord, parse_key
from cli_daw.tune import rubs

CASES = [("ambient", "4/4"), ("trip-hop", "4/4"), ("synthwave", "4/4"), ("trip-hop", "6/8"), ("synthwave", "7/8"),
         ("ambient", "3/4"), ("trip-hop", "5/4")]
SEEDS = range(1, 7)


def score(template="trip-hop", meter="4/4", seed=1, **more):
    return write(complete({"template": template, "meter": meter, "seed": seed, "minutes": 2, "band": "layered", **more}))


@pytest.mark.parametrize("template,meter", CASES)
def test_every_piece_follows_the_rules(template, meter):
    for seed in SEEDS:
        s = score(template, meter, seed)
        assert abs(s.bars * s.meter.steps / 4 * 60 / s.spec["bpm"] - 120) < 16  # about the length asked for
        assert s.sections[0].kind == "intro" and s.sections[-1].kind == "outro"
        assert max(s.sections, key=lambda x: x.energy).kind == "peak"
        assert s.sections[-1].chords[-1][2].root == s.sections[0].chords[0][2].root  # it comes home
        ranges = {"pad": (48, 76), "texture": (60, 86), "keys": (60, 98), "lead": (57, 92), "counter": (53, 71), "bass": (26, 58)}
        for part, sections in s.parts.items():
            for section in s.sections:
                for n in sections.get(section.id, []):
                    assert 0 <= n.step < section.bars * s.meter.steps and n.length > 0, (seed, part, section.id, n)
                    if part in ranges:
                        assert ranges[part][0] <= n.pitch <= ranges[part][1], (seed, part, n)


@pytest.mark.parametrize("template,meter", CASES)
def test_long_melody_notes_agree_with_the_harmony(template, meter):
    for seed in SEEDS:
        s = score(template, meter, seed)
        for part in ("lead", "bass"):
            for section in s.sections:
                for n in s.parts.get(part, {}).get(section.id, []):
                    chord, _ = section.chord(n.step / s.meter.steps)
                    allowed = chord_scale(chord, s.key)
                    if part == "lead":
                        assert n.pitch % 12 in allowed, (seed, section.id, n, chord)
                        if n.length >= 4:
                            held = any(h["change"] == "same" and h["section"] == section.id and
                                       0 <= n.step - (h["bar"] - 1 - section.start) * s.meter.steps < 2 * s.meter.steps for h in s.history)
                            assert n.pitch % 12 in chord.tones or held and not rubs(n.pitch, chord, s.key), (seed, section.id, n, chord)
                    elif n.step % s.meter.steps == 0:
                        assert n.pitch % 12 == chord.low


def test_it_develops_instead_of_looping():
    for seed in SEEDS:
        s = score(seed=seed, shape="journey")
        leads = [[(n.step, n.pitch) for n in notes] for notes in s.parts["lead"].values()]
        assert len({tuple(x) for x in leads}) == len(leads)
        assert len({c["change"] for c in s.history}) >= 3
        # The motif itself comes back, unchanged in rhythm, in more than one section.
        assert len({c["section"] for c in s.history if c["change"] in ("statement", "sequence", "same", "broad")}) >= 2
        entries = [frozenset(x.enters) for x in s.sections]
        assert len(set(entries)) >= 3  # the instrumentation changes


def test_drums_and_bass_follow_the_meter():
    for meter, backbeats, more in (("4/4", [4, 12], {"groove": "lazy"}), ("4/4", [8], {"groove": "half-time"}), ("6/8", [6], {}),
                                   ("3/4", [8], {})):
        s = score(meter=meter, seed=2, **more)
        section = next(x for x in s.sections if x.kind == "peak")
        snare = {n.step for n in s.parts["snare"][section.id] if n.accent > 0.8}
        kick = {n.step for n in s.parts["kick"][section.id]}
        assert all(bar * s.meter.steps + b in snare for bar in range(4, section.bars) for b in backbeats)
        assert all(bar * s.meter.steps in kick for bar in range(section.bars))
        assert {n.step for n in s.parts["bass"][section.id]} & kick


def test_grooves_are_different_and_chosen_by_seed():
    def pattern(name):
        s = score(groove=name, seed=2)
        section = next(x for x in s.sections if x.kind == "peak")
        return tuple(tuple(sorted(n.step for n in s.parts[d][section.id] if n.step < 16 and n.accent > 0.4)) for d in ("kick", "snare"))
    named = {name: pattern(name) for name in (*compose.GROOVES, "lazy") if name not in breaks.BREAKS}  # those differ in their quiet strokes, see test_breaks.py
    assert len(set(named.values())) == len(named)
    assert named["one-drop"][0] == (8,)  # nothing on the first beat
    assert len({score(seed=n).spec["groove"] for n in range(1, 30)}) == 6
    with pytest.raises(DawError):
        complete({"template": "trip-hop", "meter": "7/8", "groove": "funk"})


def test_odd_meters_vary_where_the_long_pulse_falls():
    found = {tuple(score(meter="7/8", seed=n).spec["grouping"]) for n in range(1, 20)}
    assert found == {(2, 2, 3), (3, 2, 2), (2, 3, 2)}
    assert score(meter="7/8", grouping=[3, 2, 2]).meter.groups == [0, 6, 10]
    with pytest.raises(DawError):
        score(meter="7/8", grouping=[2, 2])


@pytest.mark.parametrize("mode,steps", [("dorian", 5), ("phrygian", 1), ("lydian", 2), ("mixolydian", 10)])
def test_every_mode_shows_its_own_color(mode, steps):
    for seed in SEEDS:
        s = score("ambient", seed=seed, key=f"D {mode}")
        roots = {c.root for x in s.sections if x.harmony == "A" for _, _, c in x.chords}
        assert (2 + steps) % 12 in roots


def test_the_melody_is_answered_and_the_peak_lands_in_a_gap():
    s = score(seed=2, minutes=3, shape="verse-chorus", restraint=0)
    section = next(x for x in s.sections if x.theme in ("sparse", "fragment") and x.id in s.parts["lead"] and x.id in s.parts["counter"])
    lead, answers = s.parts["lead"][section.id], s.parts["counter"][section.id]
    spoken = {int(n.step // (2 * s.meter.steps)) for n in lead}
    assert answers and not spoken & {int(n.step // (2 * s.meter.steps)) for n in answers}
    before = s.sections[next(i for i, x in enumerate(s.sections) if x.kind == "peak") - 1]
    gap = before.bars * s.meter.steps - 4
    assert all(n.step + n.length <= gap for p in ("kick", "snare", "hat", "bass", "keys") for n in s.parts.get(p, {}).get(before.id, []))


def test_the_same_spec_gives_the_same_music_and_seeds_are_independent():
    spec = complete({"template": "trip-hop", "seed": 5, "band": "layered"})
    first, second = assemble.patterns(write(spec)), assemble.patterns(write(copy.deepcopy(spec)))
    assert first == second
    for layer, touched in compose.PARTS_OF.items():
        changed = assemble.patterns(write({**spec, "seeds": {layer: 77}}))
        different, same_notes = set(), lambda p: [(n["tick"], n["pitch"]) for n in p.get("notes", [])]
        for k in first:
            if changed.get(k, {}).get("notes") != first[k]["notes"]:
                part = next(p for p in reversed(k.split("-")) if p != "line" and p[:2] not in ("v0", "v1", "v2", "v3"))
                if layer == "melody" and part in players.FOLLOW and same_notes(changed.get(k, {})) == same_notes(first[k]):
                    continue  # the same notes, played with the wave of the new melody
                different.add(part)
        assert different and different <= {*touched}, layer
    assert assemble.patterns(write({**spec, "seed": 6})) != first


def test_styles_and_seeds_do_not_share_one_flavor():
    chords, motifs = set(), set()
    for template in ("ambient", "trip-hop", "synthwave"):
        for seed in range(1, 11):
            s = score(template, seed=seed, key="A minor")
            chords.add(tuple(c.name for x in s.sections[:3] for _, _, c in x.chords)[:8])
            motifs.add(tuple(s.motif))
    assert len(chords) >= 28 and len(motifs) >= 28


def test_chords_never_wander():
    keys = ("A minor", "D dorian", "E phrygian", "C major", "F lydian", "G mixolydian")
    moods = ([], ["dark", "tense"], ["hopeful"], ["dreamy", "warm"])
    for template in ("ambient", "trip-hop", "synthwave"):
        for seed in range(1, 41):
            s = score(template, seed=seed, key=keys[seed % 6], mood=moods[seed % 4], variation=(seed % 3) / 2, chords="loop",
                      key_change=seed % 5 == 0)
            assert compose.harmony_problems(s) == []
            for section in [x for x in s.sections[1:-1] if not s.raised and not (s.turn and s.turn.section == x.id)]:  # the last four chords of eight repeat the first four, but for the turn at the end
                line = [section.chord(b)[0].name for b in range(0, section.bars, s.base["bars_per_chord"])]
                assert line[4:7] == line[:3][:len(line[4:7])]


def test_the_guard_catches_the_faults_that_were_heard():
    def broken(change):
        s = score(seed=2, key="D minor", shape="journey", chords="loop")
        change(s)
        return " ".join(compose.harmony_problems(s))

    def put(names, bars=1):
        def change(s):
            s.sections[1].chords = [(i * bars, bars, parse_chord(c)) for i, c in enumerate(names)]
        return change
    assert "several forms" in broken(put(["Dm9", "Gm9", "G9", "Cadd9"]))
    assert "pace" in broken(put(["Dm9", "Bbmaj7"], bars=0.5))
    assert "different chords" in broken(put(["Dm7", "Ebmaj7", "Em7", "F#m7", "Abmaj7"]))
    assert "outside the key" in broken(put(["Dm7", "Ebmaj7", "Bmaj7"]))
    assert "home" in broken(lambda s: s.sections[-1].chords.append((3, 1, parse_chord("Gm9"))))
    given = score(progression=["Gm9", "G9", "Ebmaj7", "Bm7"])
    assert given.sections[1].chords[1][2].name == "G9"  # chords given by hand are played as they are


MODES = ("A minor", "D dorian", "E phrygian", "C major", "F lydian", "G mixolydian")


@pytest.mark.parametrize("style", compose.CHORD_STYLES)
def test_every_chord_style_holds_together_in_every_shape(style):
    for shape in compose.SHAPES:
        for i, key in enumerate(MODES):
            if style == "blues" and key.split()[1] not in compose.BLUES:
                continue
            s = score(("ambient", "trip-hop", "synthwave")[i % 3], seed=i + 1, key=key, shape=shape, chords=style, key_change=i % 2 == 0)
            assert compose.harmony_problems(s) == [], (shape, key)
            chords = [c for x in s.sections for _, _, c in x.chords]
            if style == "vamp" and shape != "through" and not s.raised:
                assert len({c.root for c in chords}) <= 3
            if style == "pedal" and not s.raised:
                assert {n.pitch % 12 for x in s.sections for n in s.parts["bass"].get(x.id, []) if n.step % (4 * s.meter.steps) == 0} == {s.key.tonic}
            if style == "long" and shape == "journey":
                line = write_harmony(s.spec, s.key)["A"]
                assert len({c.root for c in line}) >= 5 and line[:4] != line[4:]


def test_each_shape_does_what_its_name_says():
    pop = score(shape="verse-chorus", minutes=3, seed=4)
    kinds = [x.kind for x in pop.sections]
    assert kinds == ["intro", "verse", "chorus", "verse", "chorus", "bridge", "peak", "outro"]
    first, second, last = ([(n.step, n.pitch) for n in pop.parts["lead"][k] if n.step < 8 * pop.meter.steps] for k in ("chorus", "chorus-2", "peak"))
    assert first == second == last  # a chorus is only a chorus if you hear it again
    song = score(shape="aaba", minutes=3, seed=4)
    assert [x.harmony for x in song.sections[1:-1]] == ["A", "A", "B", "A"]
    build = score(shape="build", minutes=3, seed=4)
    energy = [x.energy for x in build.sections[:-1]]
    playing = [len([p for p in build.parts if x.id in build.parts[p]]) for x in build.sections[:-1]]
    assert energy == sorted(energy) and playing == sorted(playing) and playing[-1] >= playing[0] + 5
    story = score(shape="through", minutes=3, seed=4)
    assert {x.harmony for x in story.sections} == {"A", "B", "C", "D"} and len({tuple(m) for m in (story.motif, *story.motifs.values())}) == 4


def test_a_seamless_loop_has_no_start_or_end():
    for seed in range(1, 9):
        s = score(shape="seamless", seed=seed, minutes=1.5)
        assert s.bars % 8 == 0 and not {"intro", "outro"} & {x.kind for x in s.sections}
        first, last = s.sections[0], s.sections[-1]
        for part in ("pad", "bass", "kick", "hat"):  # the band is already playing
            assert min(n.step for n in s.parts[part][first.id]) < 2 * s.meter.steps, part
        assert last.chords[-1][2] != first.chords[0][2] or s.spec["chords"] == "drone"


def test_a_key_change_lifts_the_end():
    flat, up = (score(shape="verse-chorus", minutes=3, seed=5, key="C major", chords="loop", key_change=k) for k in (False, True))
    by = up.sections[-1].shift
    assert by in (1, 2) and [x.shift for x in up.sections] == [0] * 6 + [by] * 2
    for part in ("pad", "bass", "lead"):
        low, high = ([n.pitch for n in x.parts[part]["peak"]][:1 if part == "bass" else 6] for x in (flat, up))
        assert part == "pad" or {(b - a - by) % 12 for a, b in zip(low, high)} == {0}
    assert flat.parts["kick"]["peak"][0].pitch == up.parts["kick"]["peak"][0].pitch
    assert up.sections[-1].chords[-1][2].root == by


def test_the_mood_leans_the_choice_and_words_make_it():
    def share(field, value, mood):
        return sum(complete({"template": "trip-hop", "seed": n, "mood": mood})[field] == value for n in range(150))
    assert share("shape", "build", ["tense", "dark"]) > share("shape", "build", []) + 10
    assert share("chords", "blues", ["gritty", "melancholic"]) > share("chords", "blues", [])
    found = {(complete({"template": "trip-hop", "seed": n})["shape"], complete({"template": "trip-hop", "seed": n})["chords"]) for n in range(150)}
    assert len(found) > 22 and "seamless" not in {f[0] for f in found}
    for words, wish in (("trip-hop with a two-chord vamp", {"chords": "vamp"}), ("slow build, synthwave", {"shape": "build"}),
                        ("ambient game loop", {"shape": "seamless"}), ("12-bar blues trip-hop", {"chords": "blues"}),
                        ("synthwave with a verse and chorus and a key change", {"shape": "verse-chorus", "key_change": True}),
                        ("trip-hop with a descending bass line", {"chords": "descent"}), ("ambient, held bass note", {"chords": "pedal"}),
                        ("trip-hop, four-chord loop", {"chords": "loop"}), ("ambient, eight-chord progression", {"chords": "long"})):
        spec, unused = brief.read(words)
        assert {k: spec.get(k) for k in wish} == wish and not unused, words
    with pytest.raises(DawError):
        complete({"chords": "blues", "key": "E phrygian"})
    assert complete({"chords": "blues", "template": "ambient", "seed": 2})["key"].split()[1] in compose.BLUES


def test_voices_move_smoothly():
    for seed in SEEDS:
        s = score(seed=seed)
        moves = [min(abs(n - o) for o in a) for x in s.sections for a, b in zip(x.voicings, x.voicings[1:]) for n in b]
        assert sum(moves) / len(moves) < 2.6 and max(moves) <= 9
    low = voices.lead([parse_chord("Dm9")])[0]
    assert all(b - a >= 3 for a, b in zip(low, low[1:]) if a < 57)


def test_the_brief_given_is_respected():
    s = score(progression=["Dm9", "Bbmaj7", "Gm9", "A7sus4"], motif=[[0, 1, 0], [1, 0.5, 2], [1.5, 1.5, 4], [3, 1, 3]],
              without=["perc", "texture"])
    assert s.key.name == "D minor"
    assert [c.name for _, _, c in s.sections[1].chords][:4] == ["Dm9", "Bbmaj7", "Gm9", "A7sus4"]
    assert s.motif == [(0, 4, 0), (4, 2, 2), (6, 6, 4), (12, 4, 3)]
    assert not {"perc", "texture"} & set(s.parts)
    own = score(sections=[{"id": "one", "bars": 8, "energy": 0.3}, {"id": "two", "bars": 6, "energy": 0.9}])
    assert [(x.id, x.bars) for x in own.sections] == [("one", 8), ("two", 6)]
    assert "kick" not in score("ambient").parts


@pytest.mark.parametrize("wrong", [{"template": "polka"}, {"meter": "4/3"}, {"meter": "1/4"}, {"key": "H minor"}, {"bpm": 9000},
                                   {"progression": ["Dm9", "Xyz"]}, {"density": 2}, {"surprise": 1}, {"minutes": 900}])
def test_a_wrong_spec_is_refused(wrong):
    with pytest.raises(DawError):
        write(complete({"seed": 1, **wrong}))


def test_performance_is_expressive_but_bounded():
    s = score(seed=3)
    rigid = score(seed=3, performance={"style": "rigid"})
    ms = 960 * s.spec["bpm"] / 60_000
    for part, sections in s.parts.items():
        for section in (x for x in s.sections if x.id in sections):
            size = section.bars * s.meter.steps * STEP
            alive, flat = perform.play(s, part, section), perform.play(rigid, part, section)
            assert {n["velocity"] for n in flat} == {90}
            assert all(n["tick"] % STEP == 0 for n in flat)
            assert all(0 <= n["tick"] < n["tick"] + n["duration"] <= size for n in [*alive, *flat])
            if part == "kick":
                assert all(n["tick"] in {m["tick"] for m in alive} for n in flat if n["tick"] % (s.meter.steps * STEP) == 0)
            written = [round(n.step * STEP) for n in sections[section.id]]
            swing = s.spec["performance"]["swing"] * STEP
            assert all(min(abs(n["tick"] - w) for w in written) <= 45 * ms + swing for n in alive)
    lead = [n["velocity"] for x in s.sections if x.id in s.parts["lead"] for n in perform.play(s, "lead", x)]
    assert max(lead) - min(lead) >= 12


def test_no_key_is_pressed_twice_at_once():
    for seed in SEEDS:
        s = score(seed=seed)
        for part, sections in s.parts.items():
            for section in (x for x in s.sections if x.id in sections):
                last = {}
                for n in perform.play(s, part, section):
                    assert n["tick"] > last.get(n["pitch"], -1), (part, section.id, n)
                    last[n["pitch"]] = n["tick"] + n["duration"] - 1


# Originality

def tune(notes, up=0, stretch=1.0):
    at, result = 0.0, []
    for pitch, length in notes:
        result.append((at * stretch, length * stretch, pitch + up))
        at += length
    return result


def test_copies_are_found_in_any_key_and_tempo(home):
    for name, notes in originality.KNOWN.items():
        for up, stretch in ((0, 1), (5, 1), (-7, 2), (3, 0.75)):
            report = originality.check([tune(notes, up, stretch)])
            assert name in {f["source"] for f in report["findings"]}, (name, up, stretch)
    changed = list(originality.KNOWN["Greensleeves (traditional)"])
    changed[4] = (changed[4][0] + 1, changed[4][1])
    assert originality.check([tune(changed)])["result"] == "review_required"


def test_common_building_blocks_are_not_flagged(home):
    scale = [(60 + s, 1) for s in (0, 2, 4, 5, 7, 9, 11, 12, 11, 9, 7, 5, 4, 2, 0)]
    arpeggio = [(p, 0.5) for p in (57, 60, 64, 69, 64, 60) * 4]
    repeated = [(64, 0.5)] * 16
    assert originality.check([tune(scale), tune(arpeggio), tune(repeated)])["findings"] == []


def test_composed_melodies_pass_and_songs_differ_from_each_other(home):
    flagged = 0
    for seed in range(1, 25):
        spec = complete({"template": ("ambient", "trip-hop", "synthwave")[seed % 3], "seed": seed, "minutes": 1.5})
        made, report = assemble.original_score(spec)
        assert not [f for f in report["findings"] if not f["source"].startswith("your song")]
        flagged += bool(report["findings"])
        tunes = [[(n.step / 4, n.length / 4, n.pitch) for n in notes] for notes in made.parts.get("lead", {}).values()]
        originality.remember(str(seed), f"Song {seed}", tunes)
    assert flagged <= 2


def test_a_copied_motif_is_blocked(home):
    beats = tune(originality.KNOWN["In the Hall of the Mountain King (Grieg)"])[:7]
    steps = [0, 1, 2, 3, 4, 2, 4]
    with pytest.raises(DawError) as e:
        assemble.original_score(complete({"template": "ambient", "key": "B minor", "seed": 1, "bpm": 100, "minutes": 1,
                                          "progression": ["Bm"], "motif": [[a, n, d] for (a, n, _), d in zip(beats, steps)]}))
    assert e.value.code == "melody_not_original"


# Words

def test_plain_words_become_a_spec():
    spec, ignored = brief.read("Slow, melancholic trip-hop with warm pads in D minor, 3 minutes, not aggressive, 7/8")
    assert spec == {"minutes": 3, "meter": "7/8", "key": "D minor", "template": "trip-hop", "bpm": 70,
                    "mood": ["melancholic", "warm"], "avoid": ["aggressive"]}
    assert ignored == ["'pads'"]
    assert brief.read("half-time dub")[0]["groove"] == "half-time"
    spec, _ = brief.read("sparse ambient without drums, 90 seconds")
    assert spec["drums"] is False and "kick" in spec["without"] and spec["minutes"] == 1.5 and spec["density"] == 0.25
    complete(spec)


def test_names_are_never_imitated():
    spec, ignored = brief.read("dark synthwave like Some Famous Band, 120 bpm")
    assert "band" not in str(spec) and "names are not imitated" in ignored[0]


def test_keys_are_read_in_any_case():
    assert parse_key("f# minor").tonic == 6


@pytest.mark.parametrize("text, minutes", [("triumphant victory music", 0.25), ("sad music after losing, slow", 0.25), ("orchestral victory fanfare", 0.25), ("dark synthwave music", 0.5)])
def test_a_short_piece_is_one_phrase_that_lands_at_home(text, minutes):
    """Music for a win or a loss used to be 20 bars long, whatever length was asked for."""
    from cli_daw import scenes
    for seed in (1, 2, 3):
        cue = {k: v for k, v in scenes.read(text)[0][0].items() if k != "scene"}
        score = compose.write(compose.complete({**cue, "seed": seed, "minutes": minutes}))
        phrase, landing = score.sections
        seconds = score.bars * score.meter.steps * 15 / score.spec["bpm"]
        assert score.spec["shape"] == "sting" and 0.6 * minutes * 60 < seconds < 1.5 * minutes * 60, seconds
        assert landing.chords[-1][2].low == score.key.tonic
        for part, played in score.parts.items():
            assert all(n.step == 0 for n in played.get(landing.id, [])), part  # everybody arrives together, and then it rings
        assert [n.pitch % 12 for n in score.parts["lead"][landing.id]] == [score.key.tonic]


def test_a_song_of_normal_length_and_a_short_loop_keep_their_form():
    assert compose.complete({"minutes": 1, "bpm": 100, "seed": 1})["shape"] != "sting"
    assert compose.complete({"minutes": 0.25, "shape": "seamless", "seed": 1})["shape"] == "seamless"
    assert "shape" in compose.complete({"bars": 8, "seed": 1}) and compose.complete({"bars": 8, "seed": 1})["shape"] != "sting"


def test_a_chase_runs():
    for words in ("tense electronic chase, 1 minute", "a car chase", "epic orchestral battle"):
        made = complete({"seed": 5, **brief.read(words)[0]})
        assert made["drums"] and made["bpm"] >= 115, words
    assert complete({"seed": 5, **brief.read("ambient after the battle, 60 bpm")[0]})["bpm"] == 60
    assert not complete({"seed": 5, **brief.read("a slow fight without drums")[0]})["drums"]
