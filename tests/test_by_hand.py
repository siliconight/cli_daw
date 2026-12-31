"""Work without an AI app: the shelf "No AI" is for a person at the window, and no other way in may use it or name what is on it."""

import json
from pathlib import Path

import numpy as np
import pytest

from cli_daw import by_hand, library, mcp, own_sounds, studio, window
from cli_daw.errors import DawError
from cli_daw.fx import samples
from cli_daw.wavefile import encode

RATE, SECRET = 48000, "zorbling"


def noise(seed=1):
    rng, t = np.random.default_rng(seed), np.arange(RATE // 2) / RATE
    wave = rng.normal(0, 1, len(t)) * np.exp(-t / 0.08)
    return encode(np.repeat((0.6 * wave / np.abs(wave).max())[:, None], 2, 1), RATE)


@pytest.fixture
def shelf(home):
    library.prepare()
    where = own_sounds.folder() / by_hand.SHELF
    for n in (1, 2, 3):
        (where / f"{SECRET} bark {n}.wav").write_bytes(noise(n))
    return where


@pytest.fixture
def person(monkeypatch):
    """What the window says about its own process, taken back after the test."""
    monkeypatch.setattr(by_hand, "_person", True)


def everything(value) -> str:
    return json.dumps(value, default=str).lower()


def test_the_shelf_is_there_and_explains_itself(home):
    library.prepare()
    text = (own_sounds.folder() / by_hand.SHELF / "ABOUT THIS FOLDER.txt").read_text(encoding="utf-8")
    assert "Only the window" in text and "read any file" in text  # what it cannot do is said too


def test_no_ai_app_and_no_command_sees_or_uses_the_shelf(shelf, daw):
    assert SECRET not in everything(studio.my_samples()) and SECRET not in everything(studio.projects())
    with pytest.raises(DawError) as refused:
        studio.make_effects(f"a {SECRET} bark, using my sounds")
    assert SECRET not in (refused.value.message + refused.value.hint).lower().replace(f"a {SECRET} bark", "")
    made = studio.make_effects("sword clashes, using my sounds", count=2)
    assert SECRET not in everything(made) and SECRET not in Path(made["rights"]["sheet"]).read_text(encoding="utf-8").lower()
    assert SECRET not in everything(samples.load()) and not (by_hand.home() / "by-hand").exists()
    assert SECRET not in (own_sounds._state_path().read_text(encoding="utf-8") if own_sounds._state_path().exists() else "")


def test_the_shelf_keeps_its_rule_however_its_name_is_written(shelf):
    shelf.rename(shelf.with_name("moving")).rename(shelf.with_name("no ai"))
    own_sounds.sync()
    assert SECRET not in everything(samples.load())


def test_a_person_at_the_window_can_use_it(shelf, person):
    made = window.make_effects(f"a {SECRET} bark", True)
    where = Path(made["folder"])
    assert where.parents[1] == library.root() / by_hand.MADE and not by_hand.on()
    sheet = (where / "RIGHTS.txt").read_text(encoding="utf-8")
    assert SECRET in sheet and "NOT CLEAR" in sheet and "No AI took part" in sheet and by_hand.SHELF in sheet
    assert not made["rights"]["clear_for_commercial_games"]


def test_without_the_tick_it_is_a_project_like_any_other(shelf, person):
    made = window.make_effects("sword clashes", False)
    assert made["rights"]["clear_for_commercial_games"] and SECRET not in (Path(made["folder"]) / "RIGHTS.txt").read_text(encoding="utf-8")
    assert [p["name"] for p in studio.projects()["projects"]] == [made["project"]]


def test_what_was_made_with_it_is_not_offered_to_an_ai_app(shelf, person):
    made = window.make_effects(f"a {SECRET} bark", True)
    assert [(p["name"], p["private"]) for p in window.work()] == [(made["project"], True)]
    assert not studio.projects()["projects"] and SECRET not in everything(samples.load()) and SECRET not in everything(samples.origins())
    for attempt in (lambda: studio.change_effects(made["project"], made["new"][0], "heavier"), lambda: studio.undo(made["project"]), lambda: studio.export(made["project"], "flac"),
                    lambda: studio.show(made["project"])):
        with pytest.raises(DawError):
            attempt()


def test_a_song_with_the_same_name_is_not_mistaken_for_it(shelf, person):
    made = window.make_effects(f"a {SECRET} bark", True)
    (library.root() / "Music" / made["project"] / library.WORKING).mkdir(parents=True)
    with by_hand.working():
        assert studio.show(made["project"])["sounds"]
    assert library.kind_of(made["project"]) == "music"


def test_the_other_shelves_are_read_as_always(shelf, person):
    (own_sounds.folder() / own_sounds.MINE / "quabble honk.wav").write_bytes(noise(9))
    made = window.make_effects("a quabble honk", True)
    assert "quabble" in (Path(made["folder"]) / "RIGHTS.txt").read_text(encoding="utf-8")
    assert "quabble" in everything(samples.load()) and SECRET not in everything(samples.load())


def test_nothing_but_the_window_may_do_this(shelf):
    source = Path(by_hand.__file__).parent
    assert [p.name for p in source.rglob("*.py") if "by_hand.begin" in p.read_text(encoding="utf-8")] == ["window.py"]
    assert [p.name for p in source.rglob("*.py") if "by_hand.working" in p.read_text(encoding="utf-8")] == ["window.py"]
    with pytest.raises(DawError):
        window.make_effects("sword clashes", True)
    assert not by_hand.on() and "import window" not in Path(mcp.__file__).read_text(encoding="utf-8")


def test_it_is_off_again_after_a_failure(shelf, person):
    with pytest.raises(DawError):
        window.make_effects("qqqq xxxx", True)
    assert not by_hand.on()
