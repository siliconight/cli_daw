"""The rights sheet that goes with every export: in plain words, where each sound came from and what may be done with it."""

from __future__ import annotations

from datetime import date
from typing import Any

LICENSES = {
    "CC0-1.0": ("the maker gave up all rights; use, change and sell it, with no credit", "https://creativecommons.org/publicdomain/zero/1.0/"),
    "Public domain": ("nobody owns it; use, change and sell it, with no credit", ""),
    "Unlicense": ("the maker gave up all rights; use, change and sell it, with no credit", "https://unlicense.org/"),
    "Yours": ("you said that this recording is your own", "")}
LIMIT = """What this sheet can and cannot promise
  Every license above is what the page of the recording stated on the day it was fetched. That is good evidence, and
  worth keeping with your game. It is not a legal guarantee: nobody can fully prove that an uploader owned a recording.
  If a sound ever has to go, the list shows exactly which files to replace."""


def clear(source: dict[str, Any]) -> bool:
    return source["license"] in LICENSES


def effects(name: str, sounds: list[dict[str, Any]]) -> str:
    """`sounds` are the records of an export: file, made (True when the program made a part itself) and sources."""
    used: dict[str, dict[str, Any]] = {}
    files: dict[str, list[str]] = {}
    for sound in sounds:
        for source, origin in sound["sources"].items():
            origin = {k: " ".join(str(v).split())[:200] for k, v in origin.items()}  # it came from outside: keep it on one line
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
    lines += ["", "Recordings used", "  " + (f"{len(used)} recordings. The program shaped and mixed them into new sounds." if used else "None. The program made these sounds itself, from nothing.")]
    groups: dict[tuple[str, str, str], list[str]] = {}
    for source, origin in used.items():
        groups.setdefault((origin["maker"], origin["license"], origin.get("page", "")), []).append(source)
    for (maker, license, page), names in sorted(groups.items()):
        meaning, address = LICENSES.get(license, ("this license has conditions; read it first", ""))
        lines += ["", f"  By {maker}", f"    License:  {license}: {meaning}", *([f"              {address}"] if address else []),
                  *([f"    From:     {page}"] if page else [])]
        for source in sorted(names):
            origin = used[source]
            lines += [f"    - {origin.get('file', source)}, fetched {origin.get('added', 'on an unknown day')}", f"        in {', '.join(files[source])}"]
    own = [s["file"] for s in sounds if s.get("made")]
    if own:
        lines += ["", "Parts made by the program", f"  {len(own)} of the {len(sounds)} sounds also have parts that CLI DAW made itself. It claims no rights in them: they are yours."
                  if used else "  All of it. CLI DAW claims no rights in what it makes: these sounds are yours."]
    return "\n".join([*lines, "", LIMIT, "", "sources.json has the same facts for programs, with a fingerprint of every file.", ""])
