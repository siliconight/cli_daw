"""Lineups, how each player plays, and the check for playing that sounds programmed."""

import copy

import pytest

from cli_daw import assemble, compose, meter, players, sounds
from cli_daw.compose import STEP, complete, write

BANDS = [("trip-hop", "trio"), ("trip-hop", "electric"), ("trip-hop", "machines"), ("synthwave", "machines"),
         ("ambient", "chamber"), ("ambient", "drift")]
SEEDS = range(1, 6)


def score(template="trip-hop", band="trio", seed=1, **more):
    return write(complete({"template": template, "band": band, "seed": seed, "minutes": 2, **more}))


@pytest.mark.parametrize("template,band", BANDS)
@pytest.mark.parametrize("extra", [{}, {"shape": "seamless"}, {"meter": "3/4"}, {"meter": "7/8"}, {"chords": "pedal"}])
def test_nothing_in_a_lineup_sounds_programmed(template, band, extra):
    ranges = {"keys": (33, 98), "lead": (52, 96), "bass": (26, 58), "pad": (48, 78)}
    for seed in SEEDS:
        s = score(template, band, seed, **extra)
        assert players.stiffness(s, assemble.patterns(s)) == [], seed
        assert compose.harmony_problems(s) == []
        for part, sections in s.parts.items():
            for section in s.sections:
                for n in sections.get(section.id, []):
                    assert -1 < n.step < section.bars * s.meter.steps and n.length > 0, (seed, part, n)
                    assert part not in ranges or ranges[part][0] <= n.pitch <= ranges[part][1], (seed, part, n)
                    if part == "bass" and n.step % s.meter.steps == 0:
                        assert n.pitch % 12 == section.chord(n.step / s.meter.steps)[0].low


def test_the_check_hears_what_a_listener_would():
    s = score(seed=3)
    good = assemble.patterns(s)

    def faults(change):
        bad = copy.deepcopy(good)
        for name, p in bad.items():
            change(name, p)
        return " / ".join(players.stiffness(s, bad))

    assert "equally hard" in faults(lambda k, p: [n.update(velocity=80) for n in p["notes"]])
    assert "full force" in faults(lambda k, p: [n.update(velocity=125) for n in p["notes"][::2]])
    assert "exact" in faults(lambda k, p: [n.update(tick=round(n["tick"] / STEP) * STEP) for n in p["notes"]])
    assert "same length" in faults(lambda k, p: [n.update(duration=240) for n in p["notes"]])
    assert "pedal" in faults(lambda k, p: p.pop("controllers", None))
    assert "pedal" in faults(lambda k, p: p.update(controllers=[{"tick": 0, "number": 64, "value": 1.0}]) if "controllers" in p else None)

    def loop(name, p):
        bar = [n for n in p["notes"] if n["tick"] < 3840]
        p["notes"] = [{**n, "tick": n["tick"] + 3840 * b} for b in range(p["length_ticks"] // 3840) for n in bar]
    assert "repeat" in faults(loop)


def test_a_machine_is_exact_and_people_are_not():
    def offsets(band, part):
        s = score(band=band, seed=2, performance={"swing": 0})
        ms = 960 * s.spec["bpm"] / 60_000
        return [round(((n["tick"] + STEP / 2) % STEP - STEP / 2) / ms, 1) for x in s.sections if x.id in s.parts[part]
                for n in assemble.patterns(s, [part])[f"{x.id}-{part}"]["notes"] if n["tick"]]
    machine, person = offsets("machines", "kick"), offsets("trio", "kick")
    assert max(machine) - min(machine) < 1 < max(person) - min(person) < 60


def test_the_band_moves_together():
    # Hits written on the same step stay close, although the whole band drifts.
    s = score(seed=5, performance={"swing": 0})
    p, x = assemble.patterns(s), max(s.sections, key=lambda x: x.energy)
    ms = 960 * s.spec["bpm"] / 60_000
    on = {part: {round(n["tick"] / STEP): n["tick"] / ms for n in p[f"{x.id}-{part}"]["notes"]} for part in ("kick", "hat")}
    gaps = [on["kick"][k] - on["hat"][k] for k in on["kick"] if k in on["hat"]]
    assert len(gaps) > 8 and max(map(abs, gaps)) < 25


def test_a_phrase_grows_toward_its_goal_and_lets_go():
    lean = players._phrases([(0, 2, 60), (2, 2, 62), (4, 8, 67), (12, 2, 65), (14, 2, 64), (40, 4, 60)], 16)
    assert lean[0] < lean[2] < lean[4] > lean[12] > lean[14] and 40 in lean


def test_slow_sounds_are_played_early():
    assert players.early(0) == 0 and players.early(50) == pytest.approx(35) and players.early(900) == players.HEADROOM
    s = score(seed=1)
    x = max(s.sections, key=lambda x: x.energy)
    late, soon = (assemble.patterns(s, ["bass"], {"bass": a})[f"{x.id}-bass"]["notes"] for a in (0, 30))
    ms = 960 * s.spec["bpm"] / 60_000
    assert sum(a["tick"] - b["tick"] for a, b in zip(late, soon)) / len(late) / ms == pytest.approx(30, abs=2)


def test_the_seed_and_the_wishes_choose_the_lineup():
    def bands(template="trip-hop", **wish):
        return {complete({"template": template, "seed": n, **wish})["band"] for n in range(40)}
    assert bands() == {"trio", "electric", "machines"} and bands("ambient") == {"chamber", "drift"}
    assert bands(sounds={"recorded": "none"}) == {"machines"} and bands("ambient", sounds={"recorded": "none"}) == {"layered"}
    assert bands(sounds={"recorded": "all"}) == {"trio"} and bands(sounds={"keys": "Rhodes"}) == {"trio", "electric"}
    with pytest.raises(compose.DawError):
        complete({"template": "ambient", "band": "brass-band"})


def test_a_snare_needs_its_wires():
    m = {"lufs": -22, "attack_ms": 10, "sustain": -45}
    assert sounds.problem("snare", {**m, "bands": [-35, -0.1, -18.5, -38.9, -51]}) and not sounds.problem("snare", {**m, "bands": [-26, -2, -6, -9, -14]})


def test_measuring_does_not_depend_on_the_length():
    import numpy as np
    x = np.random.default_rng(1).normal(0, 0.1, (479_909, 2))  # a prime length
    assert meter.loudness(x) == pytest.approx(meter.loudness(x[:480_000 - 480]), abs=0.05)
    assert meter.bands(x) == pytest.approx(meter.bands(x[:480_000 - 480]), abs=0.2)


def test_new_songs_are_free_to_release():
    # The requirement: no royalties and no credit. See docs/rights.md.
    from test_assemble import make_library
    library = make_library()
    held = next(iter(sounds.HELD))
    for s in library["sounds"].values():
        if s["synth"] == "Synth 0":
            s["synth"] = held
    for template, band in BANDS:
        chosen = assemble.choose_sounds(score(template, band), library)
        assert held not in {s["synth"] for layers in chosen.values() for s in layers}
    assert {s["synth"] for s in sounds.rank(library, "lead", synths=[held])} == {held}  # only when asked for


@pytest.mark.parametrize("template,band", BANDS)
def test_neighboring_sections_have_different_players(template, band):
    for seed in SEEDS:
        for extra in ({}, {"shape": "verse-chorus"}, {"shape": "seamless"}):
            s = score(template, band, seed, **extra)
            who = [{p for p, v in s.parts.items() if v.get(x.id)} for x in s.sections]
            assert all(a != b for a, b in zip(who, who[1:]) if len(a) > 3), (seed, extra)
            assert len(who[max(range(len(who)), key=lambda i: s.sections[i].energy)]) >= 3


@pytest.mark.parametrize("template,band", BANDS)
def test_every_lineup_has_depth(template, band):
    # Lineups of single sounds lost a blind test to stacked ones.
    s = score(template, band, 2)
    real = assemble._real(s)
    assert len(real["pad"]) == 3 and len(real["lead"]) >= 2 and sum(len(v) for p, v in real.items() if p not in players.DRUMS) >= 8


def test_a_held_bass_has_no_holes():
    s = score("ambient", "drift", 3)
    for x in s.sections:
        if x.id in s.parts["bass"]:
            notes = assemble.patterns(s, ["bass"])[f"{x.id}-bass"]["notes"]
            written = s.parts["bass"][x.id]
            for i, (a, b) in enumerate(zip(notes, notes[1:])):
                if written[i + 1].step - written[i].step - written[i].length < 1.5 and a["pitch"] != b["pitch"]:
                    assert a["tick"] + a["duration"] >= b["tick"], (x.id, i)


def test_slow_songs_get_a_deep_bass():
    three = [{"tags": [], "m": {}}] * 3
    assert assemble._deep(score()) and assemble._deep(score("ambient", "drift")) and not assemble._deep(score("synthwave", "machines"))
    assert [assemble._drop(three, i, 0, True) for i in range(3)] == [0, 3, 6]


def test_no_lineup_leaves_a_part_without_a_room():
    for name, band in players.BANDS.items():
        parts = {*band["parts"], *band["drums"], "counter"} - {"kick"}
        assert parts <= set(band.get("sends", assemble.SENDS)), name


def test_a_named_recording_is_not_replaced_by_a_synth_of_that_name():
    m = {"lufs": -20, "peak": -5, "attack_ms": 5, "bands": [-60, -20, -3, -3, -3], "width": -20, "sustain": -30, "release": -30, "velocity": 8}
    def sound(synth, **more):
        return {"synth": synth, "name": "Tambourine", "roles": ["perc"], "tags": [], "file": "x", "measured": {"perc": m}, "problems": {}, **more}
    library = {"sounds": {"a" * 64: sound("OB-Xf"), "b" * 64: sound("Recorded percussion", recorded="t", note=54, depth={"layers": 1, "takes": 1, "apart": 1})}}
    for seed in "abcdefgh":
        assert "recorded" in sounds.choose(library, "perc", 1, seed, real=[True], like={0: "Tambourine"})[0]


@pytest.mark.parametrize("meter", ["4/4", "7/8", "3/4"])
@pytest.mark.parametrize("band", ["trio", "electric", "machines"])
def test_hats_keep_time_closed_and_open_only_as_an_accent(band, meter):
    opened = 0
    for seed in range(6):
        score = write(complete({"template": "trip-hop", "band": band, "meter": meter, "seed": seed, "minutes": 2}))
        for section in score.sections:
            hats = score.parts.get("hat", {}).get(section.id, [])
            rings = [n for n in hats if n.pitch == players.OPEN_HAT]
            opened += len(rings)
            assert all(n.pitch in (60, players.OPEN_HAT) for n in hats) and len(rings) <= section.bars / 4
            for n in rings:  # the last eighth of a phrase, and nothing else until the foot has shut it
                assert n.step % (4 * score.meter.steps) == 4 * score.meter.steps - 2
                assert not [o for o in hats if o is not n and n.step <= o.step < n.step + 2]
    assert opened


def test_an_open_hat_is_never_chosen_to_keep_time():
    m = {"lufs": -20, "peak": -5, "attack_ms": 5, "bands": [-60, -20, -8, -3, -3], "width": -20, "sustain": -40, "release": -30, "velocity": 8}
    def sound(name, **more):
        return {"synth": "x", "name": name, "roles": ["hat"], "tags": [], "file": "x", "measured": {"hat": m}, "problems": {}, **more}
    real = {"recorded": "VCSL/Idiophones/Struck Idiophones/Hi-Hat Cymbal.sfz", "depth": {"layers": 4, "takes": 2, "apart": 1}}
    found = [sound("Hat Open"), sound("Open Hihat"), sound("Hi-Hat Loose"), sound("Closed Hat"),
             sound("Hi-Hat Cymbal 1", note=42, **real), sound("Hi-Hat Cymbal 4", note=45, **real)]
    ranked = sounds.rank({"sounds": {str(i) * 64: s for i, s in enumerate(found)}}, "hat")
    assert {s["name"] for s in ranked} == {"Closed Hat", "Hi-Hat Cymbal 1"}
    assert [s["name"] for s in ranked if sounds.can_open(s)] == ["Hi-Hat Cymbal 1"]
