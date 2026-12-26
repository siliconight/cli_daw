"""The rock bassist: a rhythm that knows the kick, notes that have a reason, jobs that change, and a growling bass that stays low."""

import re
import statistics
from functools import lru_cache
from importlib import resources

import pytest

from cli_daw import bassist, brief, perform, players, production
from cli_daw.compose import base_of, complete, write
from cli_daw.theory import chord_scale

SEEDS = range(1, 13)


@lru_cache(maxsize=None)
def song(seed, minutes=1.5):
    return write(complete({"template": "folk", "band": "folk", "guitar": "rock", "seed": seed, "minutes": minutes}))


def lines(score):
    """Each section with a bass, its job, and its bars of notes."""
    for section in score.sections:
        if notes := score.parts["bass"].get(section.id):
            bars = [[n for n in notes if n.step // 16 == b] for b in range(section.bars)]
            yield section, bassist.job(score, section), bars


def rhythm(bar):
    return tuple((n.step % 16, n.accent <= bassist.GHOST) for n in bar)


@pytest.mark.parametrize("seed", SEEDS)
def test_the_bass_lands_with_the_kick_but_does_not_copy_it(seed):
    score = song(seed)
    kicks = bassist.kicks_of(score)
    hit, held = bassist.together(bassist.figure(score), kicks)
    whole = sum(map(len, kicks))
    assert hit * 2 >= whole and (held or hit < whole)
    for section, job, bars in lines(score):
        for b in range(section.enters.get("bass", 0), section.bars, 4):  # a first verse can begin without it
            assert bars[b] and bars[b][0].step % 16 == 0, "a phrase begins with the bass"


@pytest.mark.parametrize("seed", SEEDS)
def test_one_rhythm_is_recognized_and_its_ending_changes(seed):
    for section, job, bars in lines(song(seed)):
        if job != "figure" or section.bars < 8 or section.enters.get("bass"):
            continue
        for b in range(section.bars - 2):
            if b % 4 not in (2, 3) and b + 4 < section.bars and (b + 4) % 4 != 3:
                assert rhythm(bars[b]) == rhythm(bars[b + 4])
        assert rhythm(bars[3]) != rhythm(bars[1]), "the end of a phrase says something else"


@pytest.mark.parametrize("seed", SEEDS)
def test_a_new_chord_is_met_on_its_root(seed):
    score = song(seed)
    for section, job, bars in lines(score):
        for b, bar in enumerate(bars):
            chord, _ = section.chord(b)
            if job != "stay" and bar:
                assert (bar[0].pitch - section.shift - chord.low) % 12 == 0
            for i, n in enumerate(bar):  # what is no part of the chord or its scale is on the way to somewhere, and gets there
                if job != "stay" and (n.pitch - section.shift) % 12 not in {t % 12 for t in chord_scale(chord, score.key)} | {t % 12 for t in chord.tones}:
                    after = next((x for later in (bar[i + 1:], *bars[b + 1:]) for x in later), None)
                    assert n.step % 16 >= 14 and (after is None or abs(after.pitch - n.pitch) <= 2), (seed, section.id, b)


def test_the_jobs_change_so_that_a_chorus_can_be_bigger():
    seen = set()
    for seed in SEEDS:
        by_job = {}
        for section, job, bars in lines(song(seed)):
            by_job.setdefault(job, []).append(sum(map(len, bars)) / section.bars)
        seen |= set(by_job)
        busy = {job: statistics.mean(v) for job, v in by_job.items()}
        assert busy.get("hold", 0) < busy.get("figure", 4) < busy.get("drive", 9)
    assert {"hold", "figure", "drive"} <= seen


def test_silence_is_written_and_one_string_sounds_at_a_time():
    for seed in SEEDS:
        for section, job, bars in lines(song(seed)):
            notes = [n for bar in bars for n in bar]
            assert all(a.step + a.length <= b.step for a, b in zip(notes, notes[1:]))
            if job == "figure" and section.bars >= 4:
                assert max(b.step - a.step - a.length for a, b in zip(notes, notes[1:])) >= 0.5


def test_a_growling_bass_stays_on_the_lowest_six_frets():
    """Asked for by a bass player's ear: roundwound strings speak best down there. Higher notes are the exception."""
    shares = []
    for seed in range(1, 25):
        score = song(seed)
        if not bassist.deep(score.base, score.spec):
            continue
        line = [n.pitch for v in score.parts["bass"].values() for n in v]
        shares.append(bassist.on_low_frets(score))
        assert min(line) >= bassist.LOWEST and shares[-1] >= 0.55
        assert sum(p <= bassist.LOWEST + 11 for p in line) >= 0.93 * len(line)
    assert len(shares) >= 5 and statistics.mean(shares) >= 0.72


def test_a_key_that_was_asked_for_is_kept():
    for seed in range(1, 6):
        assert complete({"template": "folk", "band": "folk", "guitar": "rock", "seed": seed, "key": "C minor"})["key"] == "C minor"


def test_damped_strings_are_played_softly_enough_to_be_damped():
    """In our maps, force 1 to 40 is a hand on the string. No real note may fall in there, and every damped one has to."""
    ghosts = 0
    for seed in range(1, 16):
        score = song(seed)
        for section in score.sections:
            written = score.parts["bass"].get(section.id, [])
            if not written:
                continue
            played = sorted(perform.play(score, "bass", section), key=lambda n: n["tick"])
            assert len(played) == len(written)
            for a, b in zip(sorted(written, key=lambda n: n.step), played):
                ghosts += a.accent <= bassist.GHOST
                assert (b["velocity"] <= 40) == (a.accent <= bassist.GHOST), (seed, section.id, a.step, b["velocity"])
    assert ghosts > 10


def test_nothing_sounds_programmed():
    for seed in range(1, 7):
        score = song(seed)
        played = {f"{s.id}-{p}": {"notes": perform.play(score, p, s)} for p, v in score.parts.items() for s in score.sections if s.id in v}
        assert [f for f in players.stiffness(score, played) if f.startswith("bass")] == []


@pytest.mark.parametrize("more", [{"meter": "6/8"}, {"meter": "7/8"}, {"meter": "3/4"}, {"key_change": True}, {"shape": "sting", "minutes": 0.2}, {"shape": "seamless"},
                                  {"without": ["bass"]}, {"drums": False}, {"progression": ["Em", "G", "D", "C"]}])
def test_other_wishes_still_give_a_song(more):
    for seed in (1, 2):
        score = write(complete({"template": "folk", "band": "folk", "guitar": "rock", "seed": seed, "minutes": 1.2, **more}))
        assert ("bass" in score.parts) == ("without" not in more)


def test_words_lead_to_a_rock_band():
    for text in ("a driving alternative rock song", "moody indie rock", "grunge battle music", "a song with electric bass guitar"):
        spec = brief.read(text)[0]
        assert (spec["band"], spec["guitar"]) == ("folk", "rock"), text
    assert "guitar" not in brief.read("music for a cave of rocks")[0]
    assert base_of(complete({"seed": 1, **brief.read("garage rock")[0]}))["bass"] == "rock"


def test_the_roundwound_bass_does_not_rattle():
    """Asked for by ear: too much fret buzz. Only its softest plucks are used, the top is filtered, and the mix does not lift it again."""
    text = (resources.files("cli_daw") / "recorded/maps/electric-bass-roundwound.sfz").read_text(encoding="utf-8")
    samples = set(re.findall(r"sample=(\S+)", text))
    assert samples and all(re.search(r"_(pp|p)_rr\d\.wav$", s) for s in samples)
    assert float(re.search(r"cutoff=(\d+)", text)[1]) <= 800
    assert production.ROLES["round-bass"] != production.ROLES["electric-bass"]
