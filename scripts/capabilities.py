"""Write docs/capabilities.md: what CLI DAW can do, taken from the program itself, so that the page is never out of date.

    python scripts/capabilities.py

tests/test_capabilities.py fails when something was added and the page was not written again.
"""

from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "src"))
from cli_daw import brief, exports, settings, thesaurus, vocabulary  # noqa: E402
from cli_daw.fx import basics, invent, layered, places, recipes, repeats  # noqa: E402

PAGE = ROOT / "docs" / "capabilities.md"
SAID = {"east": "East Asia", "latin": "Latin", "steppe": "steppe and Eastern Europe", "neon": "neon city", "toybox": "toy box", "past": "Middle Ages", "daily": "daily life"}


def _plain(names: object) -> str:
    return ", ".join(SAID.get(str(n), str(n)).replace("_", " ") for n in names)  # type: ignore[attr-defined]


def _called(name: str) -> str:
    """"Flute, expressive" as "Flute (expressive)", because lists have commas of their own."""
    first, _, rest = re.sub(r"(?<=\D)(?: \d+)+$", "", name).partition(", ")
    return f"{first} ({rest})" if rest else first


def _players(wishes: vocabulary.Wishes) -> str:
    cast = wishes.get("sounds", {}).get("cast", {})
    return ", ".join(dict.fromkeys(n for part in ("keys", "lead", "pad", "bass", "texture", "kick", "snare", "hat", "perc") for n in map(_called, cast.get(part, []))))


def _first_words(pattern: str) -> str:
    """A few examples from a pattern: those that are plain words."""
    found = []
    for w in re.split(r"\|(?![^()]*\))", pattern):
        w = re.sub(r"\(\?[:!][^()]*\)\??", lambda m: "" if m[0].endswith("?") or m[0].startswith("(?!") else m[0][3:-1].split("|")[0], w)
        w = re.sub(r"\[ -\]\??", " ", re.sub(r"\w\?", "", w)).strip()
        if re.fullmatch(r"[a-z][a-z ]+|\d{4}s", w) and w not in found:
            found.append(w)
    return ", ".join(found[:5])


def _instruments() -> dict[str, list[str]]:
    """Every recorded instrument in the free library, by family. Drums with several hits are named once."""
    known = json.loads((ROOT / "src/cli_daw/packs/measured.json").read_text(encoding="utf-8"))["sounds"].values()
    families: dict[str, set[str]] = defaultdict(set)
    for s in known:
        if s["synth"].startswith("Recorded "):
            family = {"electric pianos": "keys", "keyboards": "keys", "drums": "drums and percussion", "percussion": "drums and percussion"}.get(s["synth"][9:], s["synth"][9:])
            families[family].add(_called(s["name"]))
    return {k: sorted(v) for k, v in sorted(families.items())}


def page() -> str:
    synths = json.loads((ROOT / "src/cli_daw/packs/measured.json").read_text(encoding="utf-8"))["sounds"].values()
    groups: dict[str, int] = defaultdict(int)
    for b in basics.BASICS.values():
        groups[b.group] += 1
    count = {name: sum(s["synth"] == name for s in synths) for name in ("OB-Xf", "VCSE")}
    lines = ["# What CLI DAW can do", "",
             "For people, and for AI apps that are asked *\"what is CLI DAW capable of?\"* Everything on this page can be used in a plain sentence. The page is written by",
             "`scripts/capabilities.py` from the program itself, and a test fails when it is out of date. `daw words` gives the same lists in a terminal, `daw words --json` as data. How to call the tools: [for-ai.md](for-ai.md).", "",
             "## In short", "", "- **Songs** from a sentence, 15 seconds to 6 minutes long, mixed and mastered, with stems. Places, periods and many scenes are played by real, recorded instruments.",
             "- **Sound effects** in families of variations, from recordings and layers, placed in a room.", "- **All audio of a game** in one folder that Godot 4 understands.",
             "- **Changes in plain words**: \"softer drums\", \"make it smokier\". Only that changes, and every change can be undone.",
             f"- **File types**: {', '.join(exports.KINDS)}.", "- Everything can be sold in games, films and videos, with no fee and no credit.", "",
             "## Songs", "", "### What happens", "", _plain(vocabulary.SCENES) + ".", "", "### Where it happens", "",
             "Many places bring players of their own. In a big scene, such as a battle, an orchestra plays and they join it. A fight in a jungle or between tribes gets low voices and a didgeridoo.", "",
             "| Place | Some words for it | Who plays |", "|---|---|---|"]
    lines += [f"| {_plain([name])} | {_first_words(pattern)} | {_players(more.get('players', {})) or 'follows the scene'} |" for name, (pattern, more) in vocabulary.PLACES.items()]
    lines += ["", "### Styles", "", _plain(dict.fromkeys([*brief.TEMPLATES, *vocabulary.STYLES, "rock", "heavy metal", "funk", "reggae", "blues", "waltz", "jig"])) + ".", "",
              "### Periods", "", "| Period | Some words for it | Who plays |", "|---|---|---|"]
    lines += [f"| {name} | {_first_words(pattern)} | {_players(wishes) or {'chamber': 'Piano and strings', 'machines': 'Synths and drum machines', 'electric': 'Electric band', 'layered': 'Recordings and synths together', '': 'Synths and drum machines'}.get(wishes.get('band', ''), 'Dreamy synths')} |"
              for name, (pattern, wishes) in thesaurus.PERIODS.items()]
    lines += ["", "### Flavors", "", f"Words from other senses. Each does something definite to the notes, to the mix, and to sound effects. Up to {thesaurus.MOST} in one request, also in a change: \"less rusty\", \"silkier melody\".", "",
              "| Flavor | Also | For an effect it means |", "|---|---|---|"]
    lines += [f"| {name} | {_first_words(pattern)} | {character} |" for name, (pattern, _, _, character) in thesaurus.FLAVORS.items()]
    lines += ["", "### Moods", "", _plain(brief.MOODS) + ". Most of their synonyms are understood too.", "", "### Instruments that can be asked for by name", ""]
    named = sorted({_called(n) for _, names, _ in vocabulary.INSTRUMENTS.values() for n in names})
    lines += [", ".join(named) + f". Also pianos ({', '.join(brief.PIANOS)}), acoustic and electric guitars, and sub bass.", "", "### All recorded instruments in the library", "",
              "All CC0. The composer picks from them by itself. Some play only where they suit, because they speak slowly or have few notes.", "", "| Family | Instruments |", "|---|---|"]
    lines += [f"| {family} | {', '.join(names)} |" for family, names in _instruments().items()]
    lines += ["", "### Synths and amplifiers", "", f"- **VCSE**, our own synth, with {count['VCSE']} sounds, and **OB-Xf** with {count['OB-Xf']} CC0 presets. They lead in synth styles, and in scenes without a place, such as a plain battle. Elsewhere they stay behind the real players.",
              "- **Woodgrain** and **Iron Current**, our own guitar amplifiers.", "", "## Sound effects", "", "### Kinds", "", _plain(k for k in recipes.RECIPES if k not in recipes.UNNAMED) + ".", "",
              "### How to describe one", "", f"- **Made of or on**: {', '.join(settings.MATERIALS)}, leather.", f"- **Place**: {_plain(places.PLACES)}.", f"- **Echo**: {', '.join(repeats.SAYS.values())}."]
    lines += [f"- **{trait.capitalize()}**: {', '.join(more.split()[:6])}" + (f"; or {', '.join(less.split()[:6])}" if less else "") + "." for trait, (more, less) in recipes.TRAITS.items()]
    lines += ["", "### Things that break, things in the hand, and what is wet", "",
              f"{len(layered.LAYERED)} sounds with a layer for each job: contact, weight, texture, release and what is left. A recording leads where one fits. Ask for them in plain words.", "",
              *(f"- **{title}**: {'; '.join(x.about + (' (loop)' if x.loop else '') for x in layered.LAYERED.values() if x.wet == wet)}." for title, wet in (("Dry", False), ("Wet and alive", True))),
              "- **Words for the wet ones**: thicker or runnier, stickier or more slippery, bubblier, wetter or drier, bouncier. Each changes its own layers: \"an alien egg hatching, stickier and bubblier\"."]
    lines += ["", "### Anything else", "", "A thing without a recipe is designed on the spot from what it is made of and what it does, such as \"a drawbridge lowering\". The result says that it is new, and from which parts it was built.", "",
              *(f"- **{k.capitalize()}**: {a.about}{' (can loop)' if a.lasting else ''}." for k, a in invent.ACTS.items()), "", f"Materials: {', '.join(invent.STUFF)}."]
    lines += ["", "### Basic sounds", "", f"{len(basics.BASICS)} simple sounds from our own synthesizer, ready at once, as stand-ins: {', '.join(f'{g} ({n})' for g, n in groups.items())}.", "",
              "## What it cannot do", "", "- **No singing and no speech.** There is a choir pad, and short shouts and breaths for effects.",
              "- **No recordings yet** of dogs, cats, horses, babies, crowds, church bells, phones, trains and helicopters, among others. Such a request is refused with the reason, and nothing is faked.",
              "- **No imitation** of an artist, a song, a film or a game. Describe the feeling instead.", "- **It cannot hear.** It measures levels, tone and faults. Whether something is beautiful is for your ears.", "- **Windows only** for now.", "",
              "## Tools for an AI app", "", "| Tool | What it does |", "|---|---|"]
    lines += [f"| `{name}` | {tool['title']} |" for name, tool in sorted(_tools().items())]
    return "\n".join(lines) + "\n"


def _tools() -> dict[str, dict[str, str]]:
    from cli_daw import mcp
    listed = {name: tool["about"] for name, tool in mcp.TOOLS.items()}
    return {**listed, "check_progress": {"title": "Check progress"}, "stop_work": {"title": "Stop the current work"}}


if __name__ == "__main__":
    PAGE.write_text(page(), encoding="utf-8", newline="\n")
    print(PAGE)
