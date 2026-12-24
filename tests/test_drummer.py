import pytest

from cli_daw import assemble, compose, drummer, players
from cli_daw.compose import complete, write


def song(**wishes):
    return write(complete({"template": "trip-hop", "minutes": 2, **wishes}))


def strokes(score, section):
    return score.parts.get("snare", {}).get(section.id, [])


@pytest.mark.parametrize("grouping", [[2, 2, 3], [3, 2, 2], [2, 3, 2]])
def test_seven_eighths_has_a_beat_that_follows_its_groups_or_flows_across_the_bar(grouping):
    kinds = set()
    for seed in range(12):
        s = song(meter="7/8", grouping=grouping, seed=seed, bpm=[70, 104][seed % 2], band="trio")
        beat = drummer.seven(s)
        kinds.add(beat)
        assert not (beat.slow and s.spec["bpm"] == 70)  # one backbeat every three seconds is no beat
        for bar in (0, 1):
            assert 0 in beat.kick[bar] and not set(beat.kick[bar]) & set(beat.snare[bar])
            assert beat.across or set(beat.snare[bar]) & set(s.meter.groups)
        if beat.across:  # the backbeat comes every fourth sixteenth from the first, through the bar line
            line = [b * 14 + x for b in (0, 1) for x in beat.snare[b]]
            assert line == [4, 12, 20]
        for section in s.sections:
            hard = {n.step for n in strokes(s, section) if n.accent > 0.8}
            assert hard <= {bar * 14 + x for bar in range(section.bars) for x in beat.snare[bar % 2]}
    assert kinds == set(drummer.SEVENS[tuple(s.meter.groups)])


@pytest.mark.parametrize("meter", ["4/4", "7/8", "6/8"])
def test_the_snare_has_strong_backbeats_and_far_softer_strokes_around_them(meter):
    ghosts = graces = 0
    for seed in range(6):
        s = song(meter=meter, seed=seed, band="trio")
        for section in s.sections:
            notes = strokes(s, section)
            played = players.perform(s, "snare", section, section.bars * s.meter.steps * compose.STEP) if notes else []
            hard = [p["velocity"] for n, p in zip(notes, played) if n.accent > 0.8 and n.pitch == drummer.HIT]
            light = [p["velocity"] for n, p in zip(notes, played) if n.accent < 0.25]
            ghosts += len(light)
            graces += sum(n.step != int(n.step) for n in notes)
            if hard and light:
                assert min(hard) > 75 and sum(light) / len(light) < 50
    assert ghosts > 40 and graces > 20


def test_calm_sections_knock_on_the_rim_and_only_with_a_drummer():
    found = {}
    for band in ("trio", "machines"):
        found[band] = [(section.energy, {n.pitch for n in strokes(s, section) if n.accent > 0.8})
                       for seed in range(10) for s in [song(seed=seed, band=band)] for section in s.sections if strokes(s, section)]
    rim = [e for e, keys in found["trio"] if drummer.CROSS in keys]
    assert rim and max(rim) < 0.66
    assert any(drummer.HIT in keys for _, keys in found["trio"])
    assert not any(drummer.CROSS in keys for _, keys in found["machines"])


def test_rolls_grow_and_no_hand_is_left_for_the_hat():
    rolls = 0
    for seed in range(12):
        s = song(meter=["4/4", "7/8"][seed % 2], seed=seed, band="trio", bpm=80)
        for section in s.sections:
            notes, hats = strokes(s, section), {n.step for n in s.parts.get("hat", {}).get(section.id, [])}
            quick = [n for n in notes if n.step % 1 == 0.5]
            for bar in range(section.bars):
                here = [n for n in quick if n.step // s.meter.steps == bar and n.accent > 0.3]
                if len(here) >= 2:
                    rolls += 1
                    assert here[-1].accent > here[0].accent and not hats & {n.step - 0.5 for n in here}
    assert rolls


def test_a_snare_without_the_rim_plays_a_soft_hit_instead():
    notes = [{"tick": 0, "duration": 9, "pitch": drummer.CROSS, "velocity": 110}, {"tick": 20, "duration": 9, "pitch": 60, "velocity": 100}]
    assert [(n["pitch"], n["velocity"]) for n in assemble._hits(notes)] == [(60, 70), (60, 100)]
