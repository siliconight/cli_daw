"""The rights sheet that goes with every export: in plain words, where each sound came from and what may be done with it."""

from __future__ import annotations

import json
import textwrap
from datetime import date
from functools import lru_cache
from importlib import resources
from typing import Any

from . import by_hand
from .fx.samples import TERMS
from .originality import KNOWN

LICENSES = {
    "CC0-1.0": ("the maker gave up all rights; use, change and sell it, with no credit", "https://creativecommons.org/publicdomain/zero/1.0/"),
    "Public domain": ("nobody owns it; use, change and sell it, with no credit", ""),
    "Unlicense": ("the maker gave up all rights; use, change and sell it, with no credit", "https://unlicense.org/"),
    "Yours": ("you said that this recording is your own", "")}
OWN = """Your own files
  The sounds marked "you said so" come from your folder My Samples. CLI DAW cannot check who owns them, and it answers for none of them:
  whether you may use them is up to you. Keep whatever shows that you may, such as the license or the page you got them from."""
LIMIT = """What this sheet can and cannot promise
  Every license above is what the page of the recording stated on the day it was fetched. That is good evidence, and
  worth keeping with your game. It is not a legal guarantee: nobody can fully prove that an uploader owned a recording.
  If a sound ever has to go, the list shows exactly which files to replace."""


@lru_cache
def proof() -> dict[str, Any]:
    """What each source page says about where its recordings came from. scripts/license_proof.py checks that the pages still say so."""
    return json.loads(resources.files("cli_daw").joinpath("packs/proof.json").read_text(encoding="utf-8"))


def clear(source: dict[str, Any]) -> bool:
    return source["license"] in LICENSES and source.get("checked") is True


def _song_license(license: str) -> tuple[bool, str]:
    """Whether music made with a sound may be sold without conditions, and why. docs/rights.md has the evidence."""
    if license.startswith("CC0") or license.partition(" (")[0] in LICENSES:
        return True, "you said that this is your own" if license.startswith("Yours") else "the maker gave up all rights"
    if license == TERMS:
        return False, "only you can know them; read them before you release anything"
    known = {"Included with Surge XT": "the makers say that music made with it may be sold: https://surge-synthesizer.github.io/faq",
             "Our own instrument, free to use in anything": "made for this program, free to use in anything",
             "CC-BY-4.0, free of conditions in music": "the maker sets no conditions for music; passing on the single notes needs credit",
             "Included with TyrellN6": "its license allows profit from music; do not sell its single notes as samples"}
    return license in known, known.get(license, "its license does not clearly name music; read it first")


def _said(used: list[dict[str, Any]], ours: bool) -> list[dict[str, Any]]:
    """The sources that need a license. One without any stated license says so, unless this program is its only maker."""
    own = ("Settings chosen by name", "Recorded from the track ", "This song's own drums, ")  # the drums themselves are on the list too
    return [{**u, "license": u.get("license") or "not stated"} for u in used
            if u["kind"] != "pattern" and (u.get("license") or not ours or not str(u.get("source", "")).startswith(own))]


def song_clear(used: list[dict[str, Any]], ours: bool) -> bool:
    return ours and all(_song_license(u["license"])[0] for u in _said(used, ours))


def one_line(text: str) -> str:
    return " ".join(str(text).split())[:200]


def song(name: str, used: list[dict[str, Any]], ours: bool) -> str:
    """`used` is the record that every export of a song keeps of its sources. `ours`: every step of it was made on this computer."""
    name = " ".join(name.split())
    groups: dict[tuple[str, str], set[str]] = {}
    for u in _said(used, ours):
            license = " ".join(u["license"].split())
            source, _, instrument = " ".join(str(u.get("source", "")).split())[:200].partition(", ")
            groups.setdefault((source if u["kind"] == "recorded instrument" else license.removeprefix("Included with "), license), set()).add(instrument or source)
    bad = [who for (who, license), _ in groups.items() if not _song_license(license)[0]]
    credit = sorted({" ".join(u["credit"].split()) for u in used if u.get("credit")})
    lines = [f"RIGHTS SHEET: {name}", f"Written {date.today():%Y-%m-%d}", "", "In short"]
    if not ours:
        lines += ["  NOT CHECKED. This song came from another computer, and the list below is only what its project file claims.",
                  "  Ask whoever made it for the RIGHTS.txt of their own export, and whether you may use it."]
    elif bad:
        lines += [f"  NOT FULLY CLEAR. Check these before you release it: {', '.join(bad)}"]
    else:
        lines += [
            "  Use in a commercial game, film or video:  YES", "  Release or sell it as music:              YES", "  Pay royalties or fees:                    NO",
            f"  Credit anyone:                            {'YES: ' + '; '.join(credit) if credit else 'NO, though makers enjoy it'}"]
    lines += ["", "The notes", "  Written by CLI DAW for this song. It claims no rights in them: they are yours." if ours else "  Whoever made this song has a say in them.",
              f"  The melody was compared only with {len(KNOWN)} famous old melodies and the songs made before on this computer, not with",
              "  modern music. If it reminds you of a song you know, change it before you release it.", "", "Instruments and sounds used"]
    for (who, license), names in sorted(groups.items()):
        lines += [f"  {who}", f"    License: {license}: {_song_license(license)[1]}", *(f"    - {n}" for n in sorted(names))]
    lines += ["", OWN.replace('The sounds marked "you said so"', "Some instruments")] if any(str(u.get("file", "")).startswith("own/") for u in used) else []
    return "\n".join([*lines, "", LIMIT.replace("the page of the recording stated on the day it was fetched", "its maker stated on the day we read it").replace("a recording.\n", "a sound.\n"), "",
                      "sources.json has the same facts for programs. The parts in Stems are for mixing, not for selling as samples.", ""])


def effects(name: str, sounds: list[dict[str, Any]]) -> str:
    """`sounds` are the records of an export: file, made (True when the program made a part itself) and sources."""
    name = " ".join(name.split())
    used: dict[str, dict[str, Any]] = {}
    files: dict[str, list[str]] = {}
    for sound in sounds:
        for source, origin in sound["sources"].items():
            origin = {k: v if k == "checked" else " ".join(str(v).split())[:200] for k, v in origin.items()}  # it came from outside: keep it on one line
            used[source] = origin
            files.setdefault(source, []).append(sound["file"])
    problems = [s for s, o in used.items() if not clear(o)]
    lines = [f"RIGHTS SHEET: {name}", f"Written {date.today():%Y-%m-%d} for {len(sounds)} sound{'s' if len(sounds) != 1 else ''}", "",
             "In short"]
    if problems:
        lines += [f"  NOT CLEAR. Check these before you use them: {', '.join(problems)}"]
    else:
        lines += ["  Use in a commercial game, film or video:  YES", "  Change them:                              YES",
                  "  Pay royalties or fees:                    NO", "  Credit anyone:                            NO, though makers enjoy it"]
    if by_hand.on():
        lines += ["", "How it was made", "  By a person at the window of CLI DAW, on their own computer. No AI took part: written rules chose, layered and mixed the sounds."]
    lines += ["", "Recordings used", "  " + (f"{len(used)} recordings. The program shaped and mixed them into new sounds." if used else "None. The program made these sounds itself, from nothing.")]
    groups: dict[tuple[str, str, str, bool], list[str]] = {}
    for source, origin in used.items():
        groups.setdefault((origin["maker"], origin["license"], origin.get("page", ""), origin.get("checked") is True), []).append(source)
    for (maker, license, page, _), names in sorted(groups.items()):
        checked = all(used[n].get("checked") is True for n in names)
        by_you = next((used[n]["said"] for n in names if used[n].get("said")), "")
        meaning, address = LICENSES.get(license, ("only you can know them; read them before you release anything" if license == TERMS else "this license has conditions; read it first", "")) if checked else ("NOT CHECKED. The project file claims this, but this computer does not know the recording", "")
        lines += ["", f"  By {maker}", f"    License:  {license}: {meaning}", *([f"              {address}"] if address else []),
                  *([f"    From:     {page}"] if page else []),
                  *([f"    You said so: it was in your folder \"{by_you}\". Nobody has checked it."] if by_you else [])]
        if checked and (said := proof()["pages"].get(page)):
            lines += textwrap.wrap(f"{said['says']} (Read on {proof()['read']}.)", 118, initial_indent="    Evidence: ", subsequent_indent="              ")
        for source in sorted(names):
            origin = used[source]
            lines += [f"    - {origin.get('file', source)}, fetched {origin.get('added', 'on an unknown day')}", f"        in {', '.join(files[source])}"]
    own = [s["file"] for s in sounds if s.get("made")]
    if own:
        lines += ["", "Parts made by the program", f"  {len(own)} of the {len(sounds)} sounds also have parts that CLI DAW made itself. It claims no rights in them: they are yours."
                  if used else "  All of it. CLI DAW claims no rights in what it makes: these sounds are yours."]
    lines += ["", OWN] if any(o.get("said") for o in used.values()) else []
    return "\n".join([*lines, "", LIMIT, "", "sources.json has the same facts for programs, with a fingerprint of every file.", ""])
