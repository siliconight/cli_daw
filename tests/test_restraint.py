"""The last step of writing: what the song can do without is taken away, and the silence is left alone."""

import copy
import functools

import pytest

from cli_daw import assemble, brief, compose, players, restraint, tune
from cli_daw.compose import complete, write

SEEDS = range(1, 7)
BANDS = [("trip-hop", "trio"), ("trip-hop", "electric"), ("synthwave", "machines"), ("ambient", "drift"), ("ambient", "chamber"), ("ambient", "orchestra")]


@functools.cache
def pair(template, band, seed):
    """The same song with everything in it, and after the last step."""
    spec = complete({"template": template, "band": band, "seed": seed, "minutes": 2})
    return write({**spec, "restraint": 0}), write(spec)


def notes(score, part="lead"):
    return {(s, n.step, n.pitch) for s, v in score.parts.get(part, {}).items() for n in v}


@pytest.mark.parametrize("template,band", BANDS)
def test_only_the_tune_is_taken_away_and_nothing_is_added(template, band):
    for seed in SEEDS:
        full, spare = pair(template, band, seed)
        assert notes(spare) <= notes(full)
        for part in full.parts:
            if part not in ("lead", "counter"):
                assert notes(spare, part) == notes(full, part), (seed, part)
        assert notes(spare, "counter") <= notes(full, "counter")  # nobody fills the silence


@pytest.mark.parametrize("template,band", BANDS)
def test_the_tune_leaves_room(template, band):
    shares = []
    for seed in SEEDS:
        full, spare = pair(template, band, seed)
        told = restraint.bars_of(spare)
        shares.append((sum(restraint.bars_of(full)) / len(told), sum(told) / len(told)))
        assert max((n for _, n in restraint.runs(told)), default=0) <= restraint.BREATH + 5, seed  # a peak and what falls into it may touch
    before, after = (sum(s[i] for s in shares) / len(shares) for i in (0, 1))
    assert after < 0.5 and after < 0.8 * before, (before, after)


@pytest.mark.parametrize("template,band", BANDS)
def test_the_song_keeps_what_it_has_to_say(template, band):
    for seed in SEEDS:
        full, spare = pair(template, band, seed)
        assert len(tune.problems(spare)) <= len(tune.problems(full)), seed
        peak = next(s for s in spare.sections if s.kind == "peak")
        start = {(n.step, n.pitch) for n in full.parts["lead"][peak.id] if n.step < 2 * full.meter.steps - 1}
        assert start <= {(n.step, n.pitch) for n in spare.parts["lead"][peak.id]}, "the peak begins as it was written"
        first = min(h["bar"] for h in full.history if h["change"] in tune.TOLD)
        assert first in {h["bar"] for h in spare.history}, "the idea is told before anything is left out"


@pytest.mark.parametrize("template,band", BANDS)
def test_somebody_holds_every_silence(template, band):
    for seed in SEEDS:
        _, spare = pair(template, band, seed)
        for gap in spare.left_out:
            section = next(s for s in spare.sections if s.id == gap["section"])
            at = (gap["bar"] - 1 - section.start) * spare.meter.steps
            assert restraint._held(spare, section, at, at + gap["bars"] * spare.meter.steps), (seed, gap)


def test_a_chorus_comes_back_as_it_was():
    for seed in range(1, 11):
        spec = complete({"template": "synthwave", "band": "machines", "seed": seed, "minutes": 3, "shape": "verse-chorus", "key_change": False})
        s = write(spec)
        told = [{(n.step, n.pitch) for n in s.parts["lead"][k] if n.step < 8 * s.meter.steps - 1} for k in ("chorus", "chorus-2", "peak")]
        assert told[0] == told[1] == told[2], seed


def test_a_full_piano_gets_less_on_top_of_it():
    spec = complete({"template": "trip-hop", "band": "electric", "seed": 2})
    base = compose.base_of(spec)
    assert players.guest(base, spec)
    trio = complete({"template": "trip-hop", "band": "trio", "seed": 2})
    assert not players.guest(compose.base_of(trio), trio)  # the pianist plays the tune
    assert not players.guest({"keys": "drops"}, spec)
    shares = []
    for seed in range(1, 11):
        told = restraint.bars_of(pair("trip-hop", "electric", seed)[1])
        shares.append(sum(told) / len(told))
    assert sum(shares) / len(shares) < 0.4
    assert assemble.GUEST_MARGIN < assemble.LEAD_MARGIN


def test_a_saved_song_and_one_phrase_stay_as_they_are():
    spec = complete({"template": "synthwave", "seed": 3, "minutes": 2})
    old = {k: v for k, v in spec.items() if k != "restraint"}
    assert notes(write(old)) == notes(write({**spec, "restraint": 0})) and not write(old).left_out
    assert complete({"template": "synthwave", "shape": "sting", "bars": 8})["restraint"] == 0


def test_the_same_wish_gives_the_same_silences_and_a_new_melody_keeps_its_places():
    spec = complete({"template": "trip-hop", "band": "electric", "seed": 4, "minutes": 3})
    assert write(copy.deepcopy(spec)).left_out == write(copy.deepcopy(spec)).left_out
    silent = []  # the sections that lose the whole tune
    for n in range(5):
        full, spare = (write({**spec, "seeds": {"melody": n}, "restraint": r}).parts["lead"] for r in (0, 0.6))
        silent.append(set(full) - set(spare))
    assert silent[0] and all(s == silent[0] for s in silent)


@pytest.mark.parametrize("text,much", [("a sad song, less is more", 0.85), ("minimal night music", 0.85), ("a melody-driven song", 0.0), ("a sad song", None),
                                       ("hopeful music with room to breathe", 0.85)])
def test_words_say_how_much_is_left_out(text, much):
    assert brief.read(text)[0].get("restraint") == much


def test_the_plan_says_what_was_taken_out():
    score = pair("synthwave", "machines", 2)[1]
    said = assemble.plan_of(score, {})["restraint"]
    assert said["left_out"] and 0 < said["bars_with_the_tune"] < score.bars
