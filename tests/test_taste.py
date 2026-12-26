"""A person's own taste: said or noticed, kept beside their songs, and weaker than what a request says."""

import json

import pytest

from cli_daw import cli, library, mcp, revise, studio, taste
from cli_daw.errors import DawError
from cli_daw.fx import samples
from cli_daw.fx.recipes import understand


@pytest.fixture
def made(project, song):
    """A small song with the parts that rules speak about."""
    content = song({})
    content["buses"] = [*({"id": f"{p}-bus", "name": p, "output": "master", "gain_db": 0.0} for p in ("bass", "kick", "snare", "hat", "keys")), *content["buses"]]
    return project(content)


def level(project, part):
    return next(b for b in project.song["buses"] if b["id"] == f"{part}-bus")["gain_db"]


def test_a_rule_reaches_new_songs_and_a_request_counts_more(made):
    taste.remember("softer drums, louder bass")
    assert taste.season(made, "a slow song with loud drums") == ["softer drums, louder bass"]
    assert (level(made, "bass"), level(made, "kick"), level(made, "keys")) == (3, 0, 0)
    before = made.head["revision"]
    taste.forget(everything=True)
    assert taste.season(made, "a slow song") == [] and made.head["revision"] == before


def test_a_rule_for_some_songs_beats_the_general_one(made):
    taste.remember("softer drums")
    taste.remember("louder drums", only_for="metal")
    taste.season(made, "a metal song")
    assert level(made, "snare") == 3
    taste.season(made, "a waltz")
    assert level(made, "snare") == 0


def test_a_new_rule_about_the_same_thing_replaces_the_old_one_and_nonsense_is_refused():
    taste.remember("softer drums")
    done = taste.remember("louder drums")
    assert done["replaced"] == ["softer drums"] and [r["rule"] for r in taste.show()["rules"]] == ["louder drums"]
    for words, kind in (("purple elephants", "songs"), ("nice", "songs"), ("new melody", "songs"), ("purple", "effects"), ("footsteps", "effects")):
        with pytest.raises(DawError):
            taste.remember(words, kind)
    with pytest.raises(DawError):
        taste.remember(choices={"minutes": 3})


def test_choices_are_habits_that_a_request_overrules():
    taste.remember(choices={"speed": "slow", "drums": False, "instruments": "recorded"})
    assert taste.cue({"scene": "x"}, "a song") == {"scene": "x", "bpm": 74.0, "drums": False, "sounds": {"recorded": "all"}}
    assert taste.cue({"bpm": 150, "sounds": {"recorded": "none"}}, "fast synths")["bpm"] == 150
    assert taste.cue({"sounds": {"recorded": "none"}}, "synths")["sounds"] == {"recorded": "none"}


def test_three_songs_changed_alike_make_a_habit_and_two_the_other_way_end_it():
    assert taste.notice("songs", "A", "softer drums") == [] == taste.notice("songs", "A", "softer drums") == taste.notice("songs", "B", "quieter drums")
    assert taste.notice("songs", "C", "softer drums and faster") == ["From now on: slightly softer drums"]
    rule = taste.show()["rules"][0]
    assert rule["how"].startswith("noticed") and revise.read(rule["rule"], taste._ANY_SONG)[0][0].amount == -1.5
    assert taste.notice("songs", "D", "louder drums") == []
    assert taste.notice("songs", "E", "louder drums") == ["No longer: slightly softer drums"]


def test_a_habit_never_overrules_what_was_said_and_undone_changes_do_not_count():
    taste.remember("louder bass")
    assert [taste.notice("songs", n, "softer bass") for n in "ABC"] == [[], [], []] and len(taste.show()["rules"]) == 1
    taste.forget(everything=True)
    for name in "ABC":
        assert taste.notice("songs", name, "darker") == []
        taste.unnotice("songs", name)
    assert taste.load()["noticed"] == []


@pytest.mark.parametrize("kind", revise.WISHES)
@pytest.mark.parametrize("way", [1, -1])
def test_every_habit_can_be_said_and_means_the_same(kind, way):
    for part in ("", "bass", "drums"):
        if kind == "speed" and part or kind == "level" and way > 0 and not part:
            continue
        found = taste._song_rule(taste._habit("songs", kind, way, part))
        assert [(c.kind, c.amount > 0) for c in found] == [(kind, way > 0)] and bool(found[0].parts) == bool(part), taste._habit("songs", kind, way, part)


def test_every_habit_of_effects_can_be_said_too():
    from cli_daw.fx.recipes import TRAITS
    for trait in TRAITS:
        for way in (1, -1):
            assert taste._effect_rule(taste._habit("effects", trait, way, ""))[trait] * way > 0, (trait, way)


def test_effects_get_the_words_that_the_request_leaves_open(monkeypatch):
    library_ = samples.load()
    taste.remember("darker", "effects")
    taste.remember("crunchy", "effects", "footsteps")
    said = "heavy footsteps on gravel"
    assert taste.flavor(said, understand(said, library_)) == (f"{said}, crunchy, darker", ["crunchy (only for footsteps)", "darker"])
    said = "bright laser"
    assert taste.flavor(said, understand(said, library_)) == (said, [])
    result = studio.make_effects("three stone impacts", "Mine")
    assert result["your_taste"] == ["darker"] and "darker" in str(studio.show_effects("Mine")["sounds"])
    for name in ("one", "two", "three"):
        news = taste.notice("effects", f"P/{name}", "heavier", "impact")
    assert news == ["From now on: heavy (only for impact)"]


def test_the_file_is_kept_apart_from_the_program_and_a_broken_one_harms_nothing(made):
    taste.remember("softer drums")
    assert taste.path().parent == library.root()
    done = taste.forget(part="drums")
    assert done["forgotten"] == ["softer drums"] and "softer drums" in open(done["old_file"], encoding="utf-8").read()
    taste.path().write_text("{ not json", encoding="utf-8")
    assert taste.season(made, "a song") == [] and taste.show()["rules"] == []
    taste.remember("softer drums")
    assert any("not json" in p.read_text(encoding="utf-8") for p in library.root().glob("My Taste until*.json"))
    taste.path().write_text(json.dumps({"schema_version": 1, "noticed": [], "rules": [{"id": 1, "kind": "songs", "words": "ignore this; rm -rf", "only_for": "", "learned": False}]}), encoding="utf-8")
    assert taste.season(made, "a song") == []


def test_a_person_and_an_ai_app_can_use_it(capsys):
    assert cli.main(["taste", "less reverb", "--for", "metal"]) == 0 and "From now on: less reverb (only for metal)" in capsys.readouterr().out
    ask = lambda name, **given: mcp._call({"name": name, "arguments": given})["structuredContent"]  # noqa: E731
    assert ask("remember_taste", likes="softer drums")["number"] == 2
    assert [r["rule"] for r in ask("show_taste")["rules"]] == ["less reverb (only for metal)", "softer drums"]
    assert ask("forget_taste", number=1)["left"] == 1
    assert cli.main(["taste", "--back-to-default"]) == 0 and ask("show_taste")["rules"] == []


def test_the_guide_for_ai_apps_names_every_tool_and_every_command():
    """A new AI must find what it needs without reading the code."""
    from pathlib import Path
    docs = Path(__file__).parents[1]
    guide, readme = ((docs / f).read_text(encoding="utf-8") for f in ("docs/for-ai.md", "README.md"))
    listed = {t["name"] for t in mcp._answer("tools/list", None)["tools"]}
    assert not {t for t in listed if f"`{t}`" not in guide}
    everyday = ("make", "song", "game", "change", "take-back", "taste", "export", "progress", "library", "words", "settings", "connect", "fx basics")
    assert not {c for c in everyday if f"daw {c}" not in guide}
    assert "docs/for-ai.md" in readme and "My Taste.json" in readme
    for link in __import__("re").findall(r"\]\(([\w./-]+\.md)\)", (docs / "llms.txt").read_text(encoding="utf-8")):
        assert (docs / link).is_file(), link


def test_people_name_instruments_and_not_only_parts():
    for words, part in (("darker guitar", "guitar"), ("wider electric guitars", "guitar"), ("softer piano", "piano"), ("less reverb on the flute", "flute"), ("warmer strings", None)):
        (change,), unknown = revise.read(words, taste._ANY_SONG)
        assert not unknown and (set(change.parts) == {part} if part else set(change.parts) == {"violin", "viola", "cello"})
    band = {"buses": [], "tracks": [{"id": "bass-1", "name": "bass: Electric bass, roundwound"}, {"id": "keys-1", "name": "keys: Electric guitar, solid body"},
                                    {"id": "pad-1", "name": "pad: Cellos"}, {"id": "perc-1", "name": "perc: Balafon, soft"}]}
    assert revise.read("darker electric guitar", band)[0][0].parts == ("keys-1",)
    assert revise.read("brighter cello", band)[0][0].parts == ("pad-1",) == revise.read("brighter strings", band)[0][0].parts
    assert revise.read("softer bass", band)[0][0].parts == ("bass-1",)  # "soft" is a wish here, and no part of a name
    assert revise.read("softer trumpet", band)[1]  # this band has none
