"""The same theme told as doubt, as will, and as an arrival."""

import pytest

from cli_daw import assemble, character, compose, orchestra, players


def song(template="synthwave", seed=1, **more):
    return compose.write(compose.complete({"template": template, "seed": seed, "minutes": 2, "purpose": "listen", **more}))


SONGS = [(t, b, m, s) for t, b, m in (("synthwave", "orchestra", "tense"), ("trip-hop", "trio", "dark"), ("ambient", "chamber", "hopeful"),
                                      ("synthwave", "machines", "aggressive")) for s in range(8)]


def test_the_story_decides_the_character():
    seen = set()
    for t, b, m, seed in SONGS:
        s = song(t, seed, band=b, mood=[m])
        told = [(x.kind, x.character) for x in s.sections if x.character]
        seen |= {c for _, c in told}
        assert all((k == "peak") == (c == "fulfilled") for k, c in told)
        assert assemble.plan_of(s, {})["told_as"] == {x.id: x.character for x in s.sections if x.character}
        if m == "hopeful":
            assert "determined" not in {c for _, c in told}
    assert seen == {"hesitant", "determined", "fulfilled"}


@pytest.mark.parametrize("wish", [{"purpose": "dance"}, {"purpose": "background"}, {"shape": "seamless"}])
def test_music_without_a_story_has_no_characters(wish):
    assert not any(x.character for seed in range(4) for x in song("trip-hop", seed, **wish).sections)


def test_the_idea_is_still_there_in_every_character():
    """Its rhythm and pitches, except for the landing, are those of a telling without character."""
    checked = {"hesitant": 0, "determined": 0}
    keep = character.shape
    for t, b, m, seed in SONGS:
        s = song(t, seed, band=b, mood=[m])
        for h in s.history:
            x = next(x for x in s.sections if x.id == h["section"])
            if x.character not in checked or h["change"] != "statement" or x.tune:
                continue
            begin, idea = (h["bar"] - 1 - x.start) * s.meter.steps, s.idea(x)
            if s.turn and s.turn.section == x.id and begin >= s.turn.hold * s.meter.steps - s.meter.steps:
                continue
            here = {n.step - begin for n in s.parts["lead"][x.id]}
            assert {a for a, _, _ in idea[:-1]} <= here, (t, seed, x.id, x.character)
            checked[x.character] += 1
    assert keep is character.shape and all(n > 5 for n in checked.values()), checked


def test_doubt_waits_and_stays_open_while_a_will_lands_three_times():
    waits = strikes = chances = opened = 0
    for t, b, m, seed in SONGS:
        s = song(t, seed, band=b, mood=[m])
        for h in s.history:
            x = next(x for x in s.sections if x.id == h["section"])
            if x.tune or not x.character or s.turn and s.turn.section == x.id:
                continue
            begin, steps, idea = (h["bar"] - 1 - x.start) * s.meter.steps, s.meter.steps, s.idea(x)
            here = {n.step - begin: n for n in s.parts["lead"][x.id]}
            if h["change"] == "statement" and x.character == "hesitant" and idea[-1][1] >= 5:
                assert steps + 2 in here and steps not in here
                waits += 1
            if h["change"] == "statement" and x.character == "determined" and idea[-1][1] >= 6:
                chances += 1
                strikes += {steps, steps + 2, steps + 4} <= set(here)
            if h["change"] == "cadence" and x.character == "hesitant" and h["bar"] + 1 == x.start + x.bars:
                end = max(s.parts["lead"][x.id], key=lambda n: n.step)
                assert (end.pitch - x.shift) % 12 != x.chord(end.step / steps)[0].root or len(x.chord(end.step / steps)[0].tones) < 3
                opened += 1
    assert waits > 5 and opened > 5 and strikes == chances > 3


def test_at_the_end_somebody_stands_beside_the_tune():
    found = 0
    for t, b, m, seed in SONGS:
        s = song(t, seed, band=b, mood=[m])
        for x in (x for x in s.sections if x.character == "fulfilled" and x.id in s.parts.get("counter", {})):
            top = {n.step: max(k.pitch for k in s.parts["lead"][x.id] if k.step == n.step) for n in s.parts["lead"].get(x.id, [])}
            pairs = [(top[n.step], n.pitch) for n in s.parts["counter"][x.id] if n.step in top]
            if len(pairs) >= 4 and len(pairs) == len(s.parts["counter"][x.id]):
                assert all((a - b) % 12 in (3, 4, 8, 9) for a, b in pairs), (t, seed)
                found += 1
    assert found > 4


def test_the_orchestra_keeps_its_violins_for_the_end_of_a_fight():
    for seed in range(8):
        s = song("synthwave", seed, band="orchestra", mood=["tense"])
        told = orchestra.tellers(s)
        for x in s.sections:
            if x.character == "hesitant":
                assert len(told[x.id]) == 1
            if x.character == "determined":
                assert "Violins" not in told[x.id] and len(told[x.id]) == 2
            if x.character == "fulfilled":
                assert "Violins" in told[x.id] and len(told[x.id]) >= 3


def test_a_will_is_played_harder_and_shorter_than_a_doubt():
    s = song("trip-hop", 3, band="trio", mood=["dark"])
    x = next(x for x in s.sections if s.parts["lead"].get(x.id) and x.kind != "peak")
    force, length = {}, {}
    for who in ("hesitant", "determined"):
        x.character = who
        notes = players.perform(s, "lead", x, x.bars * s.meter.steps * compose.STEP)
        force[who] = sum(n["velocity"] for n in notes) / len(notes)
        length[who] = sum(n["duration"] for n in notes)
    assert force["determined"] > force["hesitant"] + 5 and length["determined"] < length["hesitant"]
