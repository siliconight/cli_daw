"""Compares melodies with known ones, whatever their key or speed.

A match is a reason to look, not a legal finding, and no match only covers what was checked:
the melodies listed here, and earlier songs composed on this computer. Chords, scales, repeated
notes and drum grooves are common property and are not compared.
"""

from __future__ import annotations

import json
from collections import Counter
from typing import Any

from .files import app_home, save_own_json

VERSION = 1
SPAN = 7  # notes in a row that must match
Melody = list[tuple[float, float, int]]  # start, length, pitch

# Old melodies in the public domain, typed in by hand as (pitch, length in quarter notes).
KNOWN = {
    "Ode to Joy (Beethoven)": [(64, 1), (64, 1), (65, 1), (67, 1), (67, 1), (65, 1), (64, 1), (62, 1), (60, 1), (60, 1), (62, 1),
                               (64, 1), (64, 1.5), (62, .5), (62, 2)],
    "Fur Elise (Beethoven)": [(76, .5), (75, .5), (76, .5), (75, .5), (76, .5), (71, .5), (74, .5), (72, .5), (69, 1.5), (60, .5),
                              (64, .5), (69, .5), (71, 1.5)],
    "Greensleeves (traditional)": [(69, 1), (72, 2), (74, 1), (76, 1.5), (77, .5), (76, 1), (74, 2), (71, 1), (67, 1.5), (69, .5),
                                   (71, 1), (72, 2), (69, 1), (69, 1.5), (68, .5), (69, 1), (71, 2), (68, 1), (64, 2)],
    "Twinkle Twinkle (traditional)": [(60, 1), (60, 1), (67, 1), (67, 1), (69, 1), (69, 1), (67, 2), (65, 1), (65, 1), (64, 1),
                                      (64, 1), (62, 1), (62, 1), (60, 2)],
    "Dies irae (chant)": [(65, 1), (64, 1), (65, 1), (62, 1), (64, 1), (60, 1), (62, 1), (62, 1)],
    "Scarborough Fair (traditional)": [(62, 2), (62, 1), (69, 1.5), (69, .5), (69, 1), (64, 1.5), (65, .5), (64, 1), (62, 3),
                                       (69, 1), (72, 1), (74, 2), (72, 1), (69, 1), (71, 1), (67, 1), (69, 3)],
    "Swan Lake theme (Tchaikovsky)": [(66, 2), (59, .5), (61, .5), (62, .5), (64, .5), (66, 1.5), (62, .5), (66, 1.5), (62, .5),
                                      (66, 1.5), (59, .5), (62, .5), (59, .5), (55, .5), (62, .5), (59, 2)],
    "In the Hall of the Mountain King (Grieg)": [(59, .5), (61, .5), (62, .5), (64, .5), (66, .5), (62, .5), (66, 1), (65, .5),
                                                 (61, .5), (65, 1), (64, .5), (60, .5), (64, 1)],
}


def melody_of(notes: list[dict[str, Any]]) -> Melody:
    """The top line of some notes, in quarter notes."""
    top: dict[int, dict[str, Any]] = {}
    for n in notes:
        if n["tick"] not in top or n["pitch"] > top[n["tick"]]["pitch"]:
            top[n["tick"]] = n
    return [(t / 960, n["duration"] / 960, n["pitch"]) for t, n in sorted(top.items())]


def windows(melody: Melody) -> list[tuple[tuple[int, ...], tuple[float, ...], int]]:
    """Every run of notes as pitch steps and relative note spacing, so key and tempo do not matter."""
    result = []
    for i in range(len(melody) - SPAN + 1):
        run = melody[i:i + SPAN]
        steps = tuple(b[2] - a[2] for a, b in zip(run, run[1:]))
        gaps = [b[0] - a[0] for a, b in zip(run, run[1:])]
        middle = sorted(gaps)[len(gaps) // 2] or 1
        if distinctive(steps):
            result.append((steps, tuple(g / middle for g in gaps), i))
    return result


def distinctive(steps: tuple[int, ...]) -> bool:
    """False for scale runs, repeated notes and plain broken chords, which anyone may play."""
    moves = Counter(steps)
    return (len(moves) >= 3 and moves[0] <= 2 and not all(-2 <= s <= 0 for s in steps) and not all(0 <= s <= 2 for s in steps)
            and not all(abs(s) >= 3 for s in steps))


def compare(melody: Melody, known: Melody) -> dict[str, Any] | None:
    """The strongest match, or None. One changed note or a slightly different rhythm still counts."""
    best = None
    for steps, gaps, at in windows(melody):
        for other, other_gaps, there in windows(known):
            wrong = [i for i, (a, b) in enumerate(zip(steps, other)) if a != b]
            # Changing one note alters two neighboring steps, which still add up to the same total.
            one_note = len(wrong) == 2 and wrong[1] == wrong[0] + 1 and sum(steps) == sum(other)
            if wrong and not one_note:
                continue
            rhythm = sum(0.75 < a / b < 1.34 if b else a == b for a, b in zip(gaps, other_gaps)) / len(gaps)
            if rhythm < (0.65 if not wrong else 0.8):
                continue
            strength = round(0.6 * (1 if not wrong else 0.75) + 0.4 * rhythm, 2)
            if not best or strength > best["strength"]:
                best = {"strength": strength, "exact_pitches": not wrong, "start_beat": round(melody[at][0], 2), "notes": SPAN,
                        "known_beat": round(known[there][0], 2)}
    return best


def _own_path() -> Any:
    return app_home() / "melodies.json"


def own_melodies() -> dict[str, dict[str, Any]]:
    try:
        data = json.loads(_own_path().read_text(encoding="utf-8"))
        return data["songs"] if data.get("version") == VERSION else {}
    except (OSError, ValueError, KeyError, AttributeError):
        return {}


def remember(project_id: str, name: str, melodies: list[Melody]) -> None:
    """Keep a song's melodies on this computer, so later songs are not copies of it."""
    songs = own_melodies()
    songs.pop(project_id, None)
    songs[project_id] = {"name": name, "melodies": melodies}
    save_own_json(_own_path(), {"version": VERSION, "songs": dict(list(songs.items())[-200:])})


def private(report: dict[str, Any]) -> dict[str, Any]:
    """For a project file, which may be shared: without the names of the user's other songs."""
    return {**report, "findings": [{**f, "source": "one of your earlier songs"} if f["source"].startswith("your song") else f for f in report["findings"]]}


def check(melodies: list[Melody], project_id: str = "") -> dict[str, Any]:
    known = {name: [[(sum(n for _, n in notes[:i]), length, pitch) for i, (pitch, length) in enumerate(notes)]]
             for name, notes in KNOWN.items()}
    mine = {f"your song '{s['name']}'": [[tuple(n) for n in m] for m in s["melodies"]]
            for key, s in own_melodies().items() if key != project_id}
    findings = []
    for source, tunes in {**known, **mine}.items():
        matches = [m for a in melodies for b in tunes if (m := compare(a, b))]
        if matches:
            findings.append({"source": source, **max(matches, key=lambda m: m["strength"])})
    return {"version": VERSION, "result": "review_required" if findings else "no_match_in_scope", "findings": findings,
            "checked": {"public_domain_melodies": len(KNOWN), "your_songs": len(mine)},
            "note": "Only these melodies were compared. This is not a legal clearance."}
