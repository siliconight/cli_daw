"""The rules of a good bass line: room for the kick, less weight in quiet moments, and held notes that live."""

import pytest

from cli_daw import bass, orchestra
from cli_daw.compose import complete, write


def score(template="trip-hop", band="trio", seed=1, **more):
    return write(complete({"template": template, "band": band, "seed": seed, "minutes": 2, **more}))


@pytest.mark.parametrize("band", ["trio", "electric", "machines", "layered"])
def test_notes_end_before_a_kick_that_falls_inside_them(band, monkeypatch):
    changed = weight = 0
    for seed in range(1, 7):
        made = score(band=band, seed=seed)
        with monkeypatch.context() as m:
            m.setattr(bass, "_give_way", lambda *_: None)
            plain = score(band=band, seed=seed)
        for section, notes in made.parts["bass"].items():
            kicks = {n.step for n in made.parts.get("kick", {}).get(section, []) if n.accent >= 0.5}
            before = {n.step: n.length for n in plain.parts["bass"][section]}
            for n in notes:
                inside = [k for k in kicks if n.step + 2 <= k < n.step + n.length]
                if n.step % (2 * made.meter.steps) == 0:
                    weight += bool(inside)
                    assert n.length == before[n.step]
                else:
                    assert not inside and n.length >= min(1.5, before[n.step])
                    changed += n.length < before[n.step]
    assert (changed and weight) or band in ("machines", "layered")  # there, a bass note already begins on every kick


def test_quiet_sections_sing_higher_and_all_lines_stay_basses():
    lifted = 0
    for seed in (*range(1, 13), 28):  # few songs have a quiet section with a low bass, and 28 is one
        made, deep = score(seed=seed, band="layered"), score(seed=seed, band="layered", sounds={"bass": "sub"})
        for s in made.sections:
            for a, b in zip(made.parts["bass"].get(s.id, []), deep.parts["bass"].get(s.id, [])):
                assert a.pitch - b.pitch in ((0, 12) if s.energy < bass.QUIET else (0,)) and a.pitch <= 58
                lifted += a.pitch != b.pitch
    assert lifted


def test_held_basses_move_and_orchestras_change_their_colors():
    seats = [orchestra.seats(score(seed=seed, band="orchestra", mood=["serene"])) for seed in range(1, 25)]
    for part, least in (("keys", 4), ("texture", 3), ("kick", 2)):
        assert len({s[part][0]["name"] for s in seats}) >= least, part
    assert {len(s["bass"]) for s in seats} == {2, 3}
