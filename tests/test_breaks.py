"""Breakbeats: the pattern of each beat, the sample made of the song's own drums, and the words that ask for them."""

import numpy as np
import pytest

from cli_daw import breaks, brief, compose, rights
from cli_daw.fx import shape

RATE = 48000


def score_of(groove, **more):
    fast = groove in ("jungle", "drum-and-bass")
    return compose.write(compose.complete({"template": "synthwave" if fast else "trip-hop", "band": "machines" if fast else "electric", "groove": groove, "bpm": breaks.BREAKS[groove].bpm, "minutes": 1.5, "seed": 3, **more}))


@pytest.mark.parametrize("groove", breaks.BREAKS)
def test_the_backbeat_stays_and_the_quiet_strokes_stay_quiet(groove):
    score = score_of(groove)
    beat = breaks.BREAKS[groove]
    for section in score.sections:
        notes = score.parts["snare"].get(section.id, [])
        for bar in range(section.enters.get("snare", 0), section.bars if notes else 0):
            here = {int(n.step) - bar * 16: n.accent for n in notes if bar * 16 <= n.step < (bar + 1) * 16}
            if not here:  # everybody waits for the big moment
                continue
            assert here[4] >= 0.85
            ending = bar == section.bars - 1 or bar % 8 == 7 or not any(n.step >= (bar + 1) * 16 for n in notes)
            if not ending:
                assert here[12] >= 0.85 and all(a < 0.35 for s, a in here.items() if s not in (4, 12))
                assert not section.energy >= 0.45 or set(here) == {4, 12, *beat.ghosts[bar % 2]}
    kicks = score.parts["kick"]
    full = max((s for s in score.sections if s.id in kicks), key=lambda s: s.energy)
    first = full.enters.get("kick", 0)
    first += first % 2
    assert {int(n.step) - first * 16 for n in kicks[full.id] if first * 16 <= n.step < first * 16 + 16} == set(beat.kick[0])


def test_the_bass_knows_the_kicks_and_a_beat_needs_four():
    assert compose.write_groove(score_of("jungle")) == [list(b) for b in breaks.BREAKS["jungle"].kick]
    with pytest.raises(compose.DawError):
        compose.complete({"template": "trip-hop", "groove": "dusty", "meter": "7/8"})


def test_what_is_left_out_stays_out():
    assert "hat" not in score_of("breakbeat", without=["hat"]).parts
    assert not {"kick", "snare", "hat"} & set(score_of("dusty", drums=False).parts)


def phrase():
    """A click on every fourth step of two bars, each with a tone of its own."""
    step = 6000
    audio = np.zeros((32 * step, 2))
    t = np.arange(4000) / RATE
    for i in range(8):
        audio[i * 4 * step:i * 4 * step + 4000] = (np.sin(2 * np.pi * (300 + 100 * i) * t) * np.exp(-t * 40))[:, None]
    return audio, [s * step for s in range(33)]


@pytest.mark.parametrize("edit", ["plain", "answer", "shuffle", "backwards", "stop"])
def test_the_pieces_start_on_the_beat_and_nothing_clicks(edit):
    audio, starts = phrase()
    slices = breaks.cuts([(s, 0.9) for s in range(0, 32, 4)])
    made = breaks.rebuilt(audio, starts, slices, edit, 1.26, RATE)
    assert made.shape == audio.shape and np.isfinite(made).all()
    for s in range(0, 24, 4):  # the first bar and a half always stay
        assert np.abs(made[s * 6000:s * 6000 + 500]).max() > 0.3
        assert np.abs(made[s * 6000 - 20:s * 6000]).max(initial=0) < 0.02 or s == 0
    assert np.abs(np.diff(made[:, 0])).max() < 0.25
    if edit == "stop":
        assert not made[24 * 6000:].any()


def test_another_speed_changes_the_pitch_with_it():
    audio, starts = phrase()
    slices = breaks.cuts([(s, 0.9) for s in range(0, 32, 4)])
    top = [np.fft.rfftfreq(6000, 1 / RATE)[np.abs(np.fft.rfft(breaks.rebuilt(audio, starts, slices, "plain", v, RATE)[:6000, 0])).argmax()] for v in (1.0, 1.26)]
    assert top[1] / top[0] == pytest.approx(1.26, abs=0.05)


def test_ageing_brings_up_what_is_quiet_and_leaves_the_lows_to_the_kick():
    rs = np.random.RandomState(1)
    t = np.arange(RATE) / RATE
    loud, quiet = np.exp(-t * 60), 0.03 * np.exp(-((t - 0.5) % 1) * 9)
    audio = ((loud + quiet) * rs.randn(RATE) * 0.3 + 0.4 * loud * np.sin(2 * np.pi * 40 * t))[:, None].repeat(2, 1)
    made = breaks.aged(audio, breaks.BREAKS["big-beat"], RATE)
    def ratio(x):
        return np.sqrt((x[RATE // 2:RATE // 2 + 4000] ** 2).mean() / (x[:2000] ** 2).mean())
    assert len(made) == len(audio) and ratio(made) > 1.5 * ratio(shape.filtered(audio, "high", 85)[:RATE])
    assert np.abs(np.fft.rfft(made[:, 0]))[20:45].sum() < 0.35 * np.abs(np.fft.rfft(audio[:, 0]))[20:45].sum()
    assert not breaks.aged(np.zeros((100, 2)), breaks.BREAKS["jungle"], RATE).any()


def test_a_sample_never_works_against_the_kit():
    kit = np.random.RandomState(2).randn(1000, 2)
    assert breaks.polarity(-0.5 * kit, kit) == -1 and breaks.polarity(kit, kit) == 1


@pytest.mark.parametrize("groove", breaks.BREAKS)
def test_every_pair_of_bars_has_a_version_and_none_lies_on_another(groove):
    score, seen = score_of(groove), {}
    for section, bar, edit, until in breaks.plan(score):
        assert 0 <= bar <= section.bars - 2 and bar % 2 == 0 and (section.id, bar) not in seen
        assert (edit == "muffled") == (section.energy < 0.45)
        seen[section.id, bar] = edit
    assert "plain" in seen.values()


@pytest.mark.parametrize("groove", breaks.BREAKS)
def test_the_sample_is_silent_where_the_drummer_is(groove):
    score, rests = score_of(groove), 0
    lengths = {(s.id, b): u for s, b, _, u in breaks.plan(score)}
    for section in score.sections:
        steps = [n.step for d in compose.DRUMS for n in score.parts.get(d, {}).get(section.id, [])]
        for bar in range(section.enters.get("snare", 0), section.bars - 1, 2) if section.id in score.parts["snare"] else ():
            here = [s - bar * 16 for s in steps if 0 <= s - bar * 16 < 32]
            rests += not here or max(here) < 28
            if bar % 2 == 0:
                assert lengths.get((section.id, bar), 0) == ((int(max(here)) // 4 + 1) * 4 if here else 0)
    assert groove != "jungle" or rests


@pytest.mark.parametrize(("text", "groove", "bpm"), [
    ("breakbeat music", "breakbeat", 125), ("breaks music", "breakbeat", 125), ("big beat", "big-beat", 115), ("jungle beats", "jungle", 162), ("90s jungle", "jungle", 162), ("drum and bass track", "drum-and-bass", 170),
    ("dark dnb", "drum-and-bass", 170), ("trip-hop beat", "dusty", 82), ("dusty hip hop", "dusty", 82), ("1990s song", "dusty", 88)])
def test_words_find_the_beat(text, groove, bpm):
    spec, _ = brief.read(text)
    assert (spec["groove"], spec["bpm"]) == (groove, bpm) and spec["template"] in ("trip-hop", "synthwave")


@pytest.mark.parametrize("text", ["a battle in the jungle", "jungle music", "jungle drums", "a beat that breaks my heart"])
def test_other_meanings_are_left_alone(text):
    assert brief.read(text)[0].get("groove") not in breaks.BREAKS


def test_the_break_is_as_free_as_the_drums_it_is_made_of():
    drums = {"kind": "recorded instrument", "source": "Versilian Community Sample Library, Snare Drum", "license": "CC0-1.0"}
    sampled = {"kind": "audio", "source": "This song's own drums, resampled by CLI DAW"}
    assert rights.song_clear([drums, sampled], True) and "NOT FULLY CLEAR" not in rights.song("S", [drums, sampled], True)
    assert not rights.song_clear([{**drums, "license": None}, sampled], True)
    assert not rights.song_clear([drums, sampled], False)
