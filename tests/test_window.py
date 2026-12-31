"""The window of CLI DAW, used as a person would, with nothing on the screen and nothing in the speakers."""

import os
import subprocess
import sys
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk

import numpy as np
import pytest

from cli_daw import by_hand, game, library, mcp, music_setup, sandbox, scenes, studio, taste, window
from cli_daw.errors import DawError
from cli_daw.fx import recipes
from cli_daw.wavefile import encode


@pytest.fixture
def heard(monkeypatch):
    heard = []
    monkeypatch.setattr(window, "play", heard.append)
    monkeypatch.setattr(os, "startfile", heard.append, raising=False)
    return heard


@pytest.fixture
def app(home, heard, monkeypatch):
    monkeypatch.setattr(by_hand, "_person", True)
    try:
        made = window.Studio()
    except tk.TclError as e:
        pytest.skip(f"no desktop here: {e}")
    made.withdraw()
    yield made
    if made._next:
        made.destroy()
    sandbox.STOP.clear()


def parts(widget, kind):
    return [w for c in widget.winfo_children() for w in ([c] if isinstance(c, kind) else []) + parts(c, kind)]


def press(place, text):
    button = next(b for b in parts(place, ttk.Button) + parts(place, ttk.Checkbutton) if b.cget("text").startswith(text))
    assert str(button.cget("state")) != "disabled", f"{text} cannot be pressed"
    button.invoke()


def tab(app, kind):
    page = next(p for p in app.pages if isinstance(p, kind))
    app.tabs.select(page)
    app.update()
    page.seen()
    return page


def finish(app, seconds=60):
    end = time.monotonic() + seconds
    while app.busy or not app.news.empty():
        assert time.monotonic() < end, said(app)
        app.update()
        time.sleep(0.01)
    app.update()


def said(app):
    return app.said.cget("text")


@pytest.mark.parametrize("words", window.EFFECTS.values())
def test_every_effect_idea_is_understood(words):
    """What it sounds like needs the recordings that come with the program, and was tried with them."""
    asked = recipes.understand(words, {})
    assert asked["kind"] and asked["count"] == int(words.split()[0]) and set(asked["unknown"]) <= {"kicked", "gravel"}  # known to a layered recipe, and to a recording


@pytest.mark.parametrize("words", window.SONGS.values())
def test_every_song_idea_is_understood(words):
    cues, unknown = scenes.read(words)
    assert len(cues) == 1 and not unknown


@pytest.mark.parametrize("words", window.GAMES.values())
def test_every_game_idea_gives_a_list(home, words):
    pieces = game.plan(words)["pieces"]
    assert len(pieces) > 5 and {p["kind"] for p in pieces} == {"music", "effects"}


def test_the_window_can_do_what_an_ai_app_can():
    """A new ability has to come to people as well, or be named here with a reason."""
    source = Path(window.__file__).read_text(encoding="utf-8")
    here = {"make_sound_effects": "studio.make_effects", "change_sound_effects": "studio.change_effects", "design_sound": "studio.design_effect", "make_song": "studio.make_song",
            "change_song": "studio.change_song", "export_project": "studio.export", "plan_game": "game.plan", "make_game": "game.make", "show_game": "game.show", "undo_change": "studio.undo",
            "list_projects": "studio.projects", "show_project": "studio.show_effects", "remember_taste": "taste.remember", "forget_taste": "taste.forget", "show_taste": "taste.show",
            "basic_sounds": "starter.basic_sounds", "measure_song": "studio.measure", "my_samples": "studio.my_samples", "sound_help": "studio.help_effects"}
    assert set(here) == set(mcp.TOOLS)
    assert not [name for name, call in here.items() if call not in source]


def test_type_listen_and_save(app, heard, tmp_path, monkeypatch):
    page = tab(app, window.Effects)
    press(page, "Swords")
    press(page, "Make")
    press(page, "Make")  # one at a time
    assert "One thing at a time" in said(app)
    finish(app)
    assert len(page.files.paths) == 8 and "8 made" in said(app) and "Free to use" in said(app)
    press(page, "Play")
    assert heard[0] == page.files.chosen()[0] and heard[0].is_file()
    target = tmp_path / "Game"
    target.mkdir()
    monkeypatch.setattr(window.filedialog, "askdirectory", lambda **_: str(target))
    page.files.list.selection_set(list(page.files.paths)[:2])
    press(page, "Save chosen")
    assert len(list(target.glob("*.wav"))) == 2 and "Saved 2" in said(app)


def test_choices_alone_are_enough(app):
    page = tab(app, window.Effects)
    page.chosen["kind"].set("sword")
    page.chosen["weight"].set("heavy")
    page.make()
    finish(app)
    assert page.files.paths and "heavy" in studio.show_effects(studio.projects()["projects"][0]["name"])["sounds"]["sword"]["asked_for"]


def test_changing_undoing_and_exporting(app):
    window.make_effects("2 sword clashes", False)
    page = tab(app, window.Work)
    assert page.project()["kind"] == "effects" and len(page.files.paths) == 2
    page.wish.set("heavier")
    press(page, "Change")
    finish(app)
    assert "Changed" in said(app) and page.project()["versions"] == 2
    press(page, "Undo last change")
    finish(app)
    assert "Undone" in said(app) and page.project()["versions"] == 3
    page.kind.set("flac")
    press(page, "Export")
    finish(app)
    assert "Added" in said(app) and any(p.suffix == ".flac" for p in page.files.paths.values())


def test_a_sound_from_parts(app):
    page = tab(app, window.Effects)
    dialog = window.Parts(app, page)
    dialog.make()
    assert dialog.said.cget("text")  # says what is missing
    does, of = next(iter(window.invent.ACTS)), next(iter(window.invent.STUFF))
    for var, value in zip(dialog.rows[0], (does, of, "large", "0", "")):
        var.set(value)
    dialog.name.set("Odd thing")
    dialog.make()
    finish(app)
    assert page.files.paths, said(app)


def test_a_song_is_asked_for_with_everything_that_was_chosen(app, monkeypatch):
    asked = []
    monkeypatch.setattr(studio, "make_song", lambda text, **more: asked.append((text, more)) or {"songs": [{"folder": str(library.root()), "rights": {"clear_for_commercial_games": True}, "checked": {}}], "not_understood": ["zorb"]})
    page = tab(app, window.Songs)
    press(page, "Battle")
    page.chosen["mood"].set("tense")
    page.chosen["loop"].set("yes")
    page.minutes.set("2")
    press(page, "MIDI")
    press(page, "Make")
    finish(app)
    assert asked == [(window.SONGS["Battle"], {"minutes": 2.0, "choices": {"mood": ["tense"], "loop": True}, "export": ["wav", "midi", "stems"]})]
    assert "ready" in said(app) and "zorb" in said(app)
    page.minutes.set("lots")
    page.make()
    assert "0.25 to 6" in said(app)


def test_songs_say_what_is_missing(app, monkeypatch):
    monkeypatch.setattr(music_setup, "ready", lambda: False)
    page = tab(app, window.Songs)
    assert page.more.winfo_manager() and "downloaded once" in said(app)


def test_a_game_is_planned_shortened_and_made(app, monkeypatch):
    page = tab(app, window.Games)
    press(page, "Medieval")
    press(page, "Plan")
    many = len(page.facts["pieces"])
    assert f"{many} pieces" in said(app)
    page.list.selection_set(page.facts["pieces"][0]["id"])
    press(page, "Leave out chosen")
    assert len(page.facts["pieces"]) == many - 1
    asked = []
    monkeypatch.setattr(game, "make", lambda name, files: asked.append((name, files)) or {"failed": [{"piece": "a_b", "reason": "No."}]})
    press(page, "Make what is missing")
    finish(app)
    assert asked == [(page.name.get(), "small")] and "a b: No." in said(app)


def test_basic_sounds_are_listed(app, monkeypatch, tmp_path):
    (tmp_path / "ui").mkdir()
    for n in ("click_01.wav", "laser_01.wav"):
        (tmp_path / "ui" / n).write_bytes(b"x")
    monkeypatch.setattr(window.starter, "basic_sounds", lambda words="": {"folder": str(tmp_path), "count": 1, "sounds": [{"files": ["click_01.wav"]}] if words else {"ui": ["click", "laser"]}})
    page = tab(app, window.Effects)
    press(page, "Basic sounds")
    finish(app)
    assert len(page.files.paths) == 2
    page.wish.set("click")
    press(page, "Basic sounds")
    finish(app)
    assert [p.name for p in page.files.paths.values()] == ["click_01.wav"]


def test_my_samples_shows_a_person_every_shelf(app):
    shelf = window.own_sounds.folder() / by_hand.SHELF
    (shelf / "zorbling bark.wav").write_bytes(encode(np.repeat(np.random.default_rng(1).normal(0, 0.1, 9600)[:, None], 2, 1), 48000))
    page = tab(app, window.Effects)
    press(page, "My Samples")
    finish(app)
    text = parts(app, window.Reader)[0].text.get("1.0", "end")
    assert "No AI: 1 sounds" in text and "zorbling bark" in text and "YOUR RESPONSIBILITY" in text and not by_hand.on()


def test_what_it_can_make_can_be_read(app):
    press(app.foot, "What can it make")
    text = parts(app, window.Reader)[0].text.get("1.0", "end")
    assert "footstep" in text and "{" not in text and "[" not in text


def test_a_song_in_numbers(app, monkeypatch):
    monkeypatch.setattr(studio, "projects", lambda: {"projects": [{"name": "Tune", "kind": "music", "versions": 1, "folder": str(library.root())}]})
    monkeypatch.setattr(studio, "measure", lambda name: {"project": name, "loudness": -14.2, "parts": [{"bass": -20}]})
    page = tab(app, window.Work)
    press(page, "Measure")
    finish(app)
    assert said(app) == "Done." and "loudness: -14.2" in parts(app, window.Reader)[0].text.get("1.0", "end")


def test_taste_is_kept_and_given_up(app, monkeypatch):
    page = tab(app, window.Taste)
    page.wish.set("softer drums")
    press(page, "Add")
    assert [r["rule"] for r in taste.show()["rules"]] == ["softer drums"] and len(page.list.get_children()) == 1
    page.wish.set("qqqq")
    press(page, "Add")
    assert said(app) and len(page.list.get_children()) == 1
    monkeypatch.setattr(window.messagebox, "askyesno", lambda *_, **__: True)
    press(page, "Forget everything")
    assert not page.list.get_children()


def test_stop_ends_the_work_and_the_next_one_can_begin(app):
    page = tab(app, window.Effects)
    page.wish.set("40 sword clashes")
    page.make()
    app.stop()
    finish(app)
    assert "Stopped" in said(app) and not sandbox.STOP.is_set() and not studio.projects()["projects"]
    page.wish.set("1 sword clash")
    page.make()
    finish(app)
    assert "1 made" in said(app)


def test_closing_during_work_leaves_nothing_half_made(app):
    page = tab(app, window.Effects)
    page.wish.set("40 sword clashes")
    page.make()
    app.leave()
    end = time.monotonic() + 60
    while app._next:
        assert time.monotonic() < end
        app.update()
        time.sleep(0.01)
    assert not studio.projects()["projects"] and not list((library.root() / "Effects").iterdir())


def test_a_wish_that_cannot_be_met_is_said_in_plain_words(app):
    page = tab(app, window.Effects)
    page.make()
    assert "Say what" in said(app) and not app.busy
    page.wish.set("qqqq xxxx")
    page.make()
    finish(app)
    assert said(app) and "daw " not in said(app) and "Traceback" not in said(app)


def test_advice_for_a_terminal_is_left_out():
    assert window.plain("Make it first. See them with 'daw taste'. Or call make_song.") == "Make it first."


def test_saving_never_replaces_a_file(tmp_path):
    source, target = tmp_path / "Swords" / "Version 1", tmp_path / "Game"
    source.mkdir(parents=True)
    target.mkdir()
    (source / "a.wav").write_bytes(b"new")
    (source / "RIGHTS.txt").write_text("sheet", encoding="utf-8")
    (target / "a.wav").write_bytes(b"old")
    assert [p.name for p in window.keep([source / "a.wav"], target)] == ["a 2.wav", "RIGHTS Swords.txt"]
    assert (target / "a.wav").read_bytes() == b"old" and (target / "a 2.wav").read_bytes() == b"new"


def test_it_opens_as_a_program_of_its_own(home):
    done = subprocess.run([sys.executable, "-m", "cli_daw.window", "--check"], env=os.environ, capture_output=True, text=True, timeout=60)
    assert done.returncode == 0 or "TclError" in done.stderr, done.stderr
