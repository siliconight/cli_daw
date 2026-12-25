"""Finds measurable faults in a mix and repairs them with small fader moves.

Only faders are moved: never notes, sounds, effects or the arrangement. Every move has a limit, locked parts are left
alone, and nothing is saved unless a second export proves that the fault got smaller and nothing else got worse.
"""

from __future__ import annotations

import copy
import shutil
from pathlib import Path
from typing import Any

import numpy as np

from . import bounce, meter
from .errors import DawError
from .project import Project
from .song import MASTER, Song, find
from .wavefile import decode

LOWER, RAISE = 4.0, 3.0  # the most one fader may move, in dB
DEEPEST = 18.0  # the most the master may be turned down
HIDDEN = -4.0  # a melody this many dB under everything else in its range is hard to follow
CEILING = -1.0  # dBTP
NOT_RIVALS = ("kick", "snare", "hat", "perc", "drums", "space", "far", "echo", "plate")


def _hear(project: Project) -> tuple[np.ndarray, dict[str, np.ndarray], dict[str, Any]]:
    made = bounce.run(project, stems=True)
    folder = Path(made["folder"])
    parts = {f["node"]: meter.read_float(folder / f["file"]) for f in made["files"] if f["role"] == "stem"}
    return decode((folder / "master.wav").read_bytes()).samples.astype(np.float64), parts, made


def _facts(master: np.ndarray, parts: dict[str, np.ndarray], made: dict[str, Any], focus: str | None, rate: int) -> dict[str, Any]:
    first = made["files"][0]
    others = [x for n, x in parts.items() if n != focus]
    heard = focus and others and np.abs(parts[focus]).max() > 1e-5
    return {"true_peak_dbtp": meter.true_peak(master), "clipped_samples": first["clipped_samples"], "loudness_lufs": round(meter.loudness(master, rate), 1),
            "focus_margin_db": meter.margin(parts[focus], np.sum(others, axis=0), rate) if heard else None}


def _uncover(parts: dict[str, np.ndarray], focus: str, locked: set[str], rate: int) -> dict[str, float]:
    """The smallest set of moves that brings a covered part out, tried on the exported parts themselves."""
    moves: dict[str, float] = {}

    def margin() -> float:
        level = {n: 10 ** (moves.get(n, 0) / 20) for n in parts}
        return meter.margin(parts[focus] * level[focus], np.sum([x * level[n] for n, x in parts.items() if n != focus], axis=0), rate)
    rivals = [n for n in parts if n != focus and n not in locked and not n.removesuffix("-bus").startswith(NOT_RIVALS)]
    while margin() < HIDDEN + 0.3:
        open_ = [n for n in rivals if moves.get(n, 0) > -LOWER]
        if open_:
            loudest = max(open_, key=lambda n: meter.presence(parts[n], 250, 4000, rate) + moves.get(n, 0))
            moves[loudest] = round(moves.get(loudest, 0) - 0.5, 1)
        elif focus not in locked and moves.get(focus, 0) < RAISE:
            moves[focus] = round(moves.get(focus, 0) + 0.5, 1)
        else:
            break
    return moves


def run(project: Project, *, focus: str | None = None, save: bool = True) -> dict[str, Any]:
    song, rate = project.song, project.song["sample_rate"]
    master, parts, made = _hear(project)
    if made["files"][0]["silent"]:
        raise DawError("silent", "This song makes no sound, so there is nothing to repair.")
    if focus:
        focus = next((n for n in (focus, f"{focus}-bus") if n in parts), None)
        if not focus:
            raise DawError("not_found", "That part does not reach the master by itself.", f"Choose from: {', '.join(parts)}.")
    else:
        amp = any(i["id"].endswith("-amp-spring") for t in song["tracks"] for i in t.get("inserts", []))  # it sits back on purpose
        focus = None if amp else next((n for n in ("lead-bus", "lead") if n in parts), None)
    locked = set(song.get("locks", []))
    before = _facts(master, parts, made, focus, rate)
    moves: dict[str, float] = {}
    reasons, left = [], []
    if before["focus_margin_db"] is not None and before["focus_margin_db"] < HIDDEN:
        moves = _uncover(parts, focus, locked, rate)
        reasons.append({"fault": "covered", "part": focus, "measured": before["focus_margin_db"], "limit": HIDDEN, "unit": "dB against the rest, 250 to 4000 Hz"})
        if not moves:
            left.append(f"'{focus}' stays covered, because the other parts are locked.")
    clipped = before["true_peak_dbtp"] > CEILING or before["clipped_samples"]
    trial = copy.deepcopy(song)

    def turn(node: Song, by: float) -> None:
        node["gain_db"] = round(max(-144.0, min(24.0, node.get("gain_db", 0) + by)), 2)
    for name, by in moves.items():
        turn(find(trial, name), by)
    if clipped:
        reasons.append({"fault": "clipped", "part": MASTER, "measured": before["true_peak_dbtp"], "limit": CEILING, "unit": "dBTP"})
        if MASTER in locked:
            left.append("The master clips, but it is locked.")
    if not moves and (not clipped or MASTER in locked):
        return {"changed": False, "saved": False, "reasons": reasons, "moves": {}, "left": left, "before": before, "after": before, "focus": focus}
    after, down, folder = _try(project, trial, focus, rate, turn, bool(clipped) and MASTER not in locked)
    if down:
        moves[MASTER] = down
    better = (before["focus_margin_db"] is None or after["focus_margin_db"] >= before["focus_margin_db"] - 0.2) and \
        after["true_peak_dbtp"] <= max(CEILING, before["true_peak_dbtp"]) + 0.02 and after["clipped_samples"] <= before["clipped_samples"]
    if folder and not (better and save):
        shutil.rmtree(folder)  # an export of a mix that is not kept
    if not better:
        raise DawError("repair_failed", "The repair did not make this mix measurably better.", "Nothing was saved.")
    if after["focus_margin_db"] is not None and after["focus_margin_db"] < HIDDEN - 0.2:
        left.append(f"'{focus}' is still {-after['focus_margin_db']:g} dB under the rest. Larger moves are left to you.")
    if after["true_peak_dbtp"] > CEILING + 0.02:
        left.append(f"The master still peaks at {after['true_peak_dbtp']:g} dBTP.")
    if save:
        project.commit(trial, "Repair the mix: " + ", ".join(f"{n} {v:+g} dB" for n, v in moves.items()))
    return {"changed": True, "saved": save, "reasons": reasons, "moves": moves, "left": left, "before": before, "after": after, "focus": focus}


class _Draft:
    """A project whose song is not saved yet. Its exports go where the project's exports go."""

    def __init__(self, project: Project, song: Song):
        self._project, self.song = project, song
        numbers = [int(p.name[:6]) for p in (project.root / "history").glob("[0-9]*.json")]
        self.root, self.head = project.root, {**project.head, "revision": max(numbers, default=0) + 1}  # the version it is about to become

    def __getattr__(self, name: str) -> Any:
        return getattr(self._project, name)


def _try(project: Project, trial: Song, focus: str | None, rate: int, turn: Any, peaks: bool) -> tuple[dict[str, Any], float, Path | None]:
    """Export the repaired song, and turn the master down until it no longer clips."""
    end, down = next(b for b in trial["buses"] if b["id"] == MASTER), 0.0
    last: Path | None = None
    for _ in range(4):
        project.check(trial)
        master, parts, made = _hear(_Draft(project, trial))  # type: ignore[arg-type]
        if last and last != Path(made["folder"]):
            shutil.rmtree(last)  # our own attempt from a moment ago
        last = None if made["reused"] else Path(made["folder"])
        facts = _facts(master, parts, made, focus, rate)
        over = facts["true_peak_dbtp"] - CEILING
        if facts["clipped_samples"]:  # a clipped file hides how far it went over; the mix before the master tells
            over = max(over, float(20 * np.log10(np.abs(np.sum(list(parts.values()), axis=0)).max())) + end.get("gain_db", 0) - CEILING, 1.0)
        if not peaks or over <= 0 or down <= -DEEPEST:
            break
        by = -round(min(over + 0.05, DEEPEST + down), 2)
        turn(end, by)
        down = round(down + by, 2)
    return facts, down, last


def lines(r: dict[str, Any]) -> list[str]:
    if not r["reasons"]:
        return ["No clipping and no covered melody were measured, so nothing was changed.", "This says nothing about taste: listen before you release it."]
    names = {"covered": "{part} was {measured:g} dB against the rest of the mix in its range.", "clipped": "The master peaked at {measured:g} dBTP."}
    result = [names[x["fault"]].format(**x) for x in r["reasons"]] + [f"  {n}: {v:+g} dB" for n, v in r["moves"].items()]
    if r["changed"]:
        a, b = r["before"], r["after"]
        if b["focus_margin_db"] is not None:
            result.append(f"{r['focus']}: {a['focus_margin_db']:g} dB before, {b['focus_margin_db']:g} dB after.")
        result.append(f"Peak: {a['true_peak_dbtp']:g} dBTP before, {b['true_peak_dbtp']:g} after. Loudness: {a['loudness_lufs']:g} LUFS before, {b['loudness_lufs']:g} after.")
        result.append("Saved. 'daw undo' brings the old mix back." if r["saved"] else "Not saved. Run it without --dry-run to keep it.")
    return result + r["left"]
