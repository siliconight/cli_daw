"""The electric guitarist: palm mutes against open strings, meant silence, a groove that stays and endings that change."""

import re
from functools import lru_cache
from importlib import resources

import pytest

from cli_daw import bassist, brief, drummer, players, production, riffs
from cli_daw.compose import base_of, complete, write

SEEDS = range(1, 13)


@lru_cache(maxsize=None)
def song(style, seed, **more):
    return write(complete({"template": "folk", "band": "folk", "guitar": style, "seed": seed, "minutes": 1.5, **more}))


def bars_of(score, section, part="keys"):
    return [[n for n in score.parts[part].get(section.id, []) if n.step // 16 == b] for b in range(section.bars)]


def rhythm(bar):
    return sorted({(n.step % 16, n.palm) for n in bar})


def heard(bar):
    return sorted((n.step % 16, n.pitch, n.palm) for n in bar)


def chords_of(bar):
    found = {}
    for n in bar:
        if not n.palm and n.pitch > 30:
            found.setdefault(n.step, []).append(n.pitch)
    return found


@pytest.mark.parametrize("seed", SEEDS)
def test_a_heavy_riff_lives_on_the_lowest_string(seed):
    score = song("metal", seed)
    assert score.spec["key"].startswith("D ") and riffs.home(score) == 38
    for section in score.sections:
        for bar in bars_of(score, section):
            for n in bar:
                assert not n.palm or n.pitch == 38
            for chord in chords_of(bar).values():  # one finger across three strings
                low = min(chord)
                assert low - 38 in (0, 1, 3, 5, 6) and sorted(chord) == [low, low + 7, low + 12]


@pytest.mark.parametrize("seed", SEEDS)
def test_the_groove_repeats_and_only_its_ending_changes(seed):
    score = song("metal", seed)
    for section in score.sections:
        if section.kind in ("chorus", "peak") or section.energy < .45 or section.bars < 8:
            continue
        bars = bars_of(score, section)
        assert rhythm(bars[0]) == rhythm(bars[2]) == rhythm(bars[4])
        assert heard(bars[3]) != heard(bars[1]) and riffs.ending(score, section, 0) != riffs.ending(score, section, 1)


def test_every_heavy_riff_has_a_hit_a_push_an_answer_and_a_hole():
    for name, both in riffs.HEAVY.items():
        for bar in both:
            assert bar[0][0] == 0 and bar[0][3] >= .9, name
            ends = [s + n for s, n, *_ in bar]
            assert max(after - end for end, after in zip(ends, [*(s[0] for s in bar[1:]), 16])) >= .5, (name, "nobody lets go")
        assert any(w == "m" and v < .65 for bar in both for _, _, w, v in bar), (name, "no push")
        assert any(w.isdigit() and v >= .9 for bar in both for _, _, w, v in bar), (name, "no answer")
        assert not any(w in "16" for bar in both for _, _, w, _ in bar), (name, "tension belongs to the endings")


@pytest.mark.parametrize("seed", SEEDS)
def test_bass_and_bass_drum_are_part_of_the_riff(seed):
    score = song("metal", seed)
    for section in score.sections:
        keys, bass, kick = (score.parts[p].get(section.id, []) for p in ("keys", "bass", "kick"))
        struck = {}
        for n in keys:
            struck[n.step] = min(n.pitch, struck.get(n.step, 99))
        for n in bass:
            assert struck[n.step] - n.pitch == 12
        if kick and section.kind not in ("chorus", "peak"):
            assert {n.step for n in kick} <= {n.step for n in keys if n.accent >= riffs.FIRM} | {b * 16 for b in range(section.bars)}
            assert all(sum(n.step // 16 == b for n in kick) <= 1 + riffs.BACKED for b in range(section.bars))


@pytest.mark.parametrize("seed", SEEDS)
def test_rock_drums_settle_and_a_chorus_is_not_busier(seed):
    score = song("rock", seed)
    figure = set(drummer.foundation(score))
    for section in score.sections:
        for b in range(section.bars):
            kicks = {n.step % 16 for n in score.parts["kick"].get(section.id, []) if n.step // 16 == b}
            assert kicks - {drummer.LIFT} <= figure  # fewer only where the band holds its breath
            assert drummer.LIFT not in kicks or b % 8 == 7 or b == section.bars - 1
            loud = {n.step % 16 for n in score.parts["snare"].get(section.id, []) if n.step // 16 == b and n.accent >= .85}
            assert not loud or b == section.bars - 1 or b % 8 == 7 or loud == set(drummer.backbeats(score, b))


def test_palm_mutes_fade_instead_of_being_cut():
    score = song("metal", 5)
    section = next(s for s in score.sections if s.kind == "verse")
    riffs.equip(score, [{"name": riffs.ELECTRIC[0]}])
    made = [n for n in players.perform(score, "keys", section, section.bars * 16 * 240) if n["pitch"] == 38 + riffs.PALM]
    assert len({n["velocity"] for n in made}) > 8  # how long they last is tested below. The map lets the string die away after that
    for name in ("solid", "hollow"):
        text = (resources.files("cli_daw") / f"recorded/maps/electric-guitar-{name}.sfz").read_text(encoding="utf-8")
        for group in (g for g in text.split("<group>") if "ampeg_sustain=0" in g):
            assert float(re.search(r"ampeg_release=([\d.]+)", group)[1]) >= .1
            assert min(int(n) for n in re.findall(r"seq_length=(\d+)", group)) >= 4


@pytest.mark.parametrize("seed", SEEDS)
def test_rock_chords_fit_a_hand_and_never_crowd_the_low_strings(seed):
    score = song("rock", seed)
    for section in score.sections:
        if riffs.job(score, section) == "picked":
            continue
        for bar in bars_of(score, section):
            for chord in chords_of(bar).values():
                chord = sorted(chord)
                assert len(chord) <= 3 and all(b - a >= 3 for a, b in zip(chord, chord[1:])) and chord[-1] - chord[0] <= 13


def test_the_guitar_changes_its_job_and_stays_for_the_chorus():
    seen = set()
    for seed in SEEDS:
        for style in riffs.STYLES:
            score = song(style, seed)
            for section in score.sections:
                if style == "rock":
                    seen.add(riffs.job(score, section))
                if section.kind in ("chorus", "peak"):
                    assert score.parts["keys"].get(section.id), "a band without its guitars"
                    assert not any(n.palm for n in score.parts["keys"][section.id])
    assert seen == {"picked", "open", "muted", "stabs"}


def test_palm_mutes_have_keys_of_their_own_and_only_if_the_guitar_has_them():
    score = song("metal", 1)
    section = next(s for s in score.sections if any(n.palm for n in score.parts["keys"].get(s.id, [])))
    size = section.bars * 16 * 240

    def keys(layers):
        riffs.equip(score, layers)
        return {n["pitch"] for n in players.perform(score, "keys", section, size)}
    assert 38 + riffs.PALM in keys([{"name": riffs.ELECTRIC[0]}])
    assert max(keys([{"name": "Archtop guitar"}])) < 38 + riffs.PALM
    for name in ("solid", "hollow"):
        text = (resources.files("cli_daw") / f"recorded/maps/electric-guitar-{name}.sfz").read_text(encoding="utf-8")
        held = {k for a, b in re.findall(r"lokey=(\d+) hikey=(\d+)", text) for k in range(int(a), int(b) + 1)}
        assert set(range(36, 89)) | set(range(36 + riffs.PALM, 65 + riffs.PALM)) <= held


def test_an_amplifier_is_set_with_known_knobs():
    for sound in production.AMPS.values():
        assert set(sound) <= set(production.AMP_KNOBS) and all(0 <= v <= 1 for v in sound.values())
    assert set(production.AMP_REST) == set(production.AMP_KNOBS)


def test_plain_words_find_the_guitarist():
    for words, style in (("a heavy metal boss battle", "metal"), ("a chunky drop D riff", "metal"), ("crushing guitars", "metal"),
                         ("an alternative rock song", "rock"), ("an electric guitar song", "rock")):
        assert brief.read(words)[0]["guitar"] == style, words
    assert "guitar" not in brief.read("metal pipes in a factory")[0]


def test_other_bands_never_get_a_bare_pickup():
    for style in ("strum", "pick", "wide", "lyre"):
        spec = complete({"template": "folk", "band": "folk", "guitar": style, "seed": 1, "minutes": 1.5})
        assert not {n for names in base_of(spec)["cast"].values() for n in names} & {*riffs.ELECTRIC, bassist.DEEP}


@pytest.mark.parametrize("seed", SEEDS)
def test_a_heavy_song_is_carried_by_its_riff(seed):
    score = song("metal", seed)
    assert set(score.parts) <= {"keys", "bass", "kick", "snare", "hat", "perc"} and all(score.parts["keys"].get(s.id) for s in score.sections)


@pytest.mark.parametrize("seed", range(1, 7))
def test_a_muted_stroke_stops_and_leaves_a_hole(seed):
    """Without real silence between them, palm mutes are only a quieter wall."""
    score = song("metal", seed)
    riffs.equip(score, [{"name": riffs.ELECTRIC[0]}])
    tick = 60_000 / score.spec["bpm"] / 960
    for section in score.sections:
        made = players.perform(score, "keys", section, section.bars * 16 * 240)
        mutes = [n for n in made if n["pitch"] >= 38 + riffs.PALM]
        assert all(25 < n["duration"] * tick < 220 for n in mutes)
        starts = sorted({n["tick"] for n in made})
        assert all(n["tick"] + n["duration"] <= min([s for s in starts if s > n["tick"] + 60] or [1e9]) + 40 for n in mutes)


def test_heavy_riffs_know_damped_strokes_and_the_bass_leaves_them_alone(monkeypatch):
    monkeypatch.setattr(riffs, "riff", lambda _: "late answer")
    score = write(complete({"template": "folk", "band": "folk", "guitar": "metal", "seed": 3, "minutes": 1.5}))
    damped = {(s, n.step) for s, notes in score.parts["keys"].items() for n in notes if riffs.DEAD <= n.pitch < riffs.DEAD + 4}
    assert damped and not damped & {(s, n.step) for s, notes in score.parts["bass"].items() for n in notes}


@pytest.mark.parametrize("style, most", [("rock", 8), ("metal", 5)])
def test_hats_lead_and_follow_and_stay_out_of_a_heavy_verse(style, most):
    score = song(style, 2, bpm=100, groove="backbeat")
    verse = next(s for s in score.sections if s.energy < 0.8 and score.parts["hat"].get(s.id))
    notes = [n for n in score.parts["hat"][verse.id] if n.step % 2 == 0]
    on = [n.accent for n in notes if n.step % 4 == 0]
    off = [n.accent for n in notes if n.step % 4 == 2 and n.pitch == 60]
    assert len(notes) <= most * verse.bars and min(on) > max(off, default=0) and len({round(a, 2) for a in on}) >= 3


def test_heavy_guitars_stand_close():
    """The balance brings the reverb to the level of its style, whatever is sent there. So a dry style needs a low level as well."""
    heavy, rock = (song(s, 2).base for s in ("metal", "rock"))
    assert heavy["reverb"]["level"] <= rock["reverb"]["level"] - 6 and heavy["sends"]["keys"] <= heavy["sends"]["snare"] - 9 and not heavy["echoes"]
