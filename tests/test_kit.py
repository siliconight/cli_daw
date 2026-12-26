"""The rock kit: crashes and open cymbals where they belong, and a floor tom that keeps time where nobody wants cymbals."""
import re
from pathlib import Path

import pytest

from cli_daw import brief, compose, kit, players, sounds
from cli_daw.errors import DawError

MAPS = Path(sounds.__file__).parent / "recorded" / "maps"


def song(text, seed, **more):
    wishes, _ = brief.read(text)
    return compose.write(compose.complete({**wishes, "seed": seed, "minutes": 1.5, **more}))


@pytest.mark.parametrize("figure", kit.FIGURES)
def test_the_figures_are_whole_bars_that_two_hands_can_play(figure):
    tom, kick, snare = kit.FIGURES[figure]
    assert len(tom) == len(kick) == len(snare) == (6 if "sway" in figure else 8)
    assert kick.count("X") <= 2, "the bass drum chooses the heavy steps"
    assert not any(a != "." and b != "." for a, b in zip(tom, snare)), "the hand that keeps the time has left the tom to strike the snare"


@pytest.mark.parametrize("text", ["rock song with a floor tom beat", "rock song with no cymbals", "heavy metal with floor toms, no cymbals", "tribal floor toms", "a slow rock song in 6/8 with a floor tom groove"])
def test_no_cymbal_is_heard_with_a_floor_tom_groove(text):
    for seed in range(6):
        score = song(text, seed)
        assert score.spec["groove"] == kit.FLOOR and "hat" not in score.parts
        struck = [n for notes in score.parts["perc"].values() for n in notes]
        assert struck and not {n.pitch for n in struck} & set(kit.CYMBALS)
        assert score.base["cast"]["perc"] == [kit.CYMBALS_AND_TOMS]


def test_the_floor_tom_has_strong_and_light_strokes_and_choruses_grow_by_force():
    checked = 0
    for seed in range(10):
        score = song("rock song with a floor tom beat", seed)
        for section in score.sections:
            toms, name = score.parts["perc"].get(section.id, []), kit.figure(score, section)
            if "o" in kit.FIGURES[name][0] and toms:
                force = {n.accent for n in toms}
                assert max(force) - min(force) > 0.3
            if section.kind == "chorus" and toms:
                verse = next((s for s in score.sections if s.kind == "verse" and score.parts["perc"].get(s.id)), None)
                if verse:
                    checked += 1
                    assert max(n.accent for n in toms) > max(n.accent for n in score.parts["perc"][verse.id])
    assert checked


def test_a_floor_tom_groove_ends_on_one_low_stroke():
    for seed in range(5):
        score = song("rock song with a floor tom beat", seed)
        last = score.sections[-1]
        at = (last.bars - 1) * score.meter.steps
        assert [n.step for n in score.parts["perc"][last.id] if n.step >= at] == [at]


def test_the_floor_tom_needs_a_meter_it_knows():
    with pytest.raises(DawError):
        compose.complete({"template": "folk", "band": "folk", "guitar": "rock", "groove": kit.FLOOR, "meter": "7/8"})
    with pytest.raises(DawError):
        compose.complete({"template": "cyberpunk", "band": "cyberpunk", "groove": kit.FLOOR})


@pytest.mark.parametrize("text", ["an alternative rock song in 4/4", "a heavy metal song"])
def test_rock_choruses_open_their_cymbals(text):
    ways = set()
    for seed in range(14):
        score = song(text, seed)
        for a, section in zip(score.sections, score.sections[1:]):
            perc, hats = score.parts.get("perc", {}).get(section.id, []), score.parts.get("hat", {}).get(section.id, [])
            if section.kind not in ("chorus", "peak") or "hat" not in section.enters or not perc:
                continue
            assert any(n.step == 0 and n.pitch == kit.CRASH for n in perc), "a chorus begins with a crash"
            assert not any(n.step == 0 for n in hats), "that hand is on the crash"
            both = {n.step for n in perc if n.pitch in kit.CYMBALS} & {n.step for n in hats}
            assert not both
            ways |= {"loose"} if any(n.pitch == kit.LOOSE for n in hats) else {n.pitch for n in perc if n.pitch in kit.CYMBALS and n.step % 16 == 4}
    assert len(ways) >= 2, "songs differ in how they open up"


def test_a_rock_song_without_hats_has_no_crash_either():
    score = song("an alternative rock song in 4/4", 3, without=["hat"], groove="backbeat")
    assert not {n.pitch for v in score.parts.get("perc", {}).values() for n in v} & set(kit.CYMBALS)


def test_words_about_cymbals_do_not_turn_a_piano_into_a_rock_band():
    wishes, _ = brief.read("ambient piano without cymbals")
    assert "groove" not in wishes and "guitar" not in wishes and "hat" in wishes["without"]
    assert brief.read("dark cinematic war music")[0].get("groove") is None


def test_every_written_drum_is_on_the_map():
    text = (MAPS / "rusty-toms-cymbals.sfz").read_text(encoding="utf-8")
    keys = {int(k) for k in re.findall(r"key=(\d+)", text)}
    floor = 43 - sounds.WRITTEN["perc"]
    assert {k + floor for k in (kit.LOW, kit.TOM, kit.MID, kit.HIGH, *kit.CYMBALS)} == keys
    hats = {int(k) for k in re.findall(r"key=(\d+)", (MAPS / "rusty-hihat.sfz").read_text(encoding="utf-8"))}
    assert {42 + k - sounds.WRITTEN["hat"] for k in (sounds.WRITTEN["hat"], kit.LOOSE, players.OPEN_HAT)} == hats


def test_every_force_has_a_recording():
    for path in MAPS.glob("rusty-*.sfz"):
        covered: dict[str, set[int]] = {}
        for low, high, key in re.findall(r"<group> lovel=(\d+) hivel=(\d+).*? key=(\d+)", path.read_text(encoding="utf-8")):
            here = set(range(int(low), int(high) + 1))
            assert not covered.setdefault(key, set()) & here, "two recordings would sound at once"
            covered[key] |= here
        assert covered and all(v == set(range(1, 128)) for v in covered.values()), path.name


def test_the_list_that_we_ship_knows_each_recorded_sound_once_and_as_it_is_now():
    """A map that was changed is a new sound. Its old entry would be chosen as well, with measurements that are no longer true."""
    import hashlib
    import json
    shipped = json.loads((MAPS.parents[1] / "packs/measured.json").read_text(encoding="utf-8"))["sounds"]
    found = [(s["recorded"], s.get("note")) for s in shipped.values() if "recorded" in s]
    assert len(found) == len(set(found))
    for digest, sound in shipped.items():
        if (path := MAPS / str(sound.get("recorded", "")).rpartition("/")[2]).is_file() and "note" in sound:
            now = hashlib.sha256(path.read_bytes()).hexdigest()
            assert digest == hashlib.sha256(f"{now}:{sound['note']}".encode()).hexdigest(), sound["name"]


def test_a_hard_stroke_on_the_hats_is_much_louder_than_a_light_one():
    import json
    shipped = json.loads((MAPS.parents[1] / "packs/measured.json").read_text(encoding="utf-8"))["sounds"]
    soft, _, hard = next(s for s in shipped.values() if s["name"] == "Rock hi-hat 1")["measured"]["hat"]["range"]["forces"]
    assert hard - soft > 18
